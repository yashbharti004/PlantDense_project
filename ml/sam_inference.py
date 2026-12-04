"""
PlantDense — Standalone SAM Inference Script.

Can be run in Google Colab or locally for testing SAM on satellite imagery.
Independent of the backend — useful for experimentation.

Usage:
    python sam_inference.py --image path/to/image.tif --output masks.json
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

import numpy as np

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sam_inference")


def load_image(path: str) -> np.ndarray:
    """Load an image from file (supports GeoTIFF via rasterio or regular via PIL)."""
    path = Path(path)

    if path.suffix.lower() in ('.tif', '.tiff'):
        try:
            import rasterio
            with rasterio.open(path) as src:
                # Read RGB bands (1, 2, 3)
                bands = min(3, src.count)
                img = src.read(list(range(1, bands + 1)))
                img = np.moveaxis(img, 0, -1)  # CHW → HWC

                # Normalize to uint8
                if img.dtype != np.uint8:
                    for i in range(img.shape[2]):
                        band = img[:, :, i].astype(np.float32)
                        p2, p98 = np.percentile(band[band > 0], [2, 98]) if np.any(band > 0) else (0, 1)
                        band = np.clip((band - p2) / (p98 - p2 + 1e-10) * 255, 0, 255)
                        img[:, :, i] = band.astype(np.uint8)
                    img = img.astype(np.uint8)

                return img
        except ImportError:
            logger.warning("rasterio not available, trying PIL")

    from PIL import Image
    img = Image.open(path).convert("RGB")
    return np.array(img)


def run_sam(image: np.ndarray, model_type: str = "vit_b", device: str = "cpu"):
    """Run SAM automatic mask generator."""
    import torch
    from segment_anything import sam_model_registry, SamAutomaticMaskGenerator

    logger.info("Loading SAM model: %s on %s", model_type, device)

    if model_type == "vit_t":
        from mobile_sam import sam_model_registry as reg
    else:
        reg = sam_model_registry

    # Download checkpoint
    from huggingface_hub import hf_hub_download
    if model_type == "vit_t":
        ckpt = hf_hub_download("dhkim2810/MobileSAM", "mobile_sam.pt")
    else:
        ckpt = hf_hub_download("facebook/sam-vit-base", "pytorch_model.bin")

    sam = reg[model_type](checkpoint=ckpt)
    sam.to(device)
    sam.eval()

    generator = SamAutomaticMaskGenerator(
        model=sam,
        points_per_side=32,
        pred_iou_thresh=0.86,
        stability_score_thresh=0.92,
        min_mask_region_area=100,
    )

    logger.info("Generating masks for image: %s", image.shape)
    masks = generator.generate(image)
    logger.info("Generated %d masks", len(masks))

    return masks


def masks_to_json(masks: list[dict]) -> list[dict]:
    """Convert SAM masks to JSON-serializable format."""
    results = []
    for m in masks:
        results.append({
            "area": int(m["area"]),
            "bbox": [int(x) for x in m["bbox"]],
            "predicted_iou": float(m["predicted_iou"]),
            "stability_score": float(m["stability_score"]),
            "point_coords": m.get("point_coords", []),
        })
    return results


def main():
    parser = argparse.ArgumentParser(description="PlantDense SAM Inference")
    parser.add_argument("--image", required=True, help="Path to input image")
    parser.add_argument("--output", default="masks.json", help="Output JSON path")
    parser.add_argument("--model", default="vit_b", choices=["vit_b", "vit_t"])
    parser.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    args = parser.parse_args()

    image = load_image(args.image)
    masks = run_sam(image, args.model, args.device)
    results = masks_to_json(masks)

    with open(args.output, "w") as f:
        json.dump(results, f, indent=2)

    logger.info("Saved %d masks to %s", len(results), args.output)
    print(f"\nResults: {len(results)} masks detected")
    print(f"Saved to: {args.output}")


if __name__ == "__main__":
    main()
