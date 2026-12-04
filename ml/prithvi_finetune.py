"""
PlantDense — Prithvi Fine-Tuning Script.

Fine-tunes Prithvi-EO-2.0 with a plantation classification head
using Dynamic World / ESA WorldCover as weak label sources.

Designed for Google Colab free GPU tier.

Usage:
    python prithvi_finetune.py --data_dir ./training_data --epochs 10
"""

from __future__ import annotations

import argparse
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("prithvi_finetune")


def main():
    parser = argparse.ArgumentParser(description="Prithvi Fine-Tuning for Plantation Classification")
    parser.add_argument("--model", default="ibm-nasa-geospatial/Prithvi-EO-2.0-300M-TL")
    parser.add_argument("--data_dir", default="./training_data")
    parser.add_argument("--output_dir", default="./weights")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch_size", type=int, default=4)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--freeze_backbone", action="store_true", default=True)
    args = parser.parse_args()

    logger.info("=" * 60)
    logger.info("Prithvi Fine-Tuning for Plantation Classification")
    logger.info("=" * 60)
    logger.info("Model: %s", args.model)
    logger.info("Freeze backbone: %s", args.freeze_backbone)
    logger.info("Epochs: %d, Batch size: %d, LR: %s", args.epochs, args.batch_size, args.lr)

    try:
        from terratorch.registry import BACKBONE_REGISTRY
        import torch
        import torch.nn as nn
        from torch.utils.data import DataLoader, TensorDataset

        # Load backbone
        logger.info("Loading Prithvi backbone...")
        backbone = BACKBONE_REGISTRY.build(args.model)

        if args.freeze_backbone:
            for param in backbone.parameters():
                param.requires_grad = False
            logger.info("Backbone frozen — training classification head only")

        # Classification head for 5 classes:
        # plantation, natural_vegetation, bare_soil, built_up, water
        num_classes = 5
        # The head architecture depends on backbone output shape
        # This is a template — adjust embed_dim based on actual backbone
        embed_dim = 768  # Prithvi-300M embedding dimension

        classifier = nn.Sequential(
            nn.AdaptiveAvgPool1d(1),
            nn.Flatten(),
            nn.Linear(embed_dim, 256),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(256, num_classes),
        )

        logger.info("Classification head: %d → %d classes", embed_dim, num_classes)
        logger.info("")
        logger.info("⚠️  This script requires training data in %s/", args.data_dir)
        logger.info("   Format: HLS-format GeoTIFFs with 6 bands (B/G/R/NIR/SWIR1/SWIR2)")
        logger.info("   Labels: Dynamic World / ESA WorldCover weak labels")
        logger.info("")
        logger.info("To generate training data:")
        logger.info("  1. Select AOIs with known plantation boundaries")
        logger.info("  2. Export HLS imagery via GEE")
        logger.info("  3. Extract Dynamic World 'trees' class as weak labels")
        logger.info("  4. Optionally refine labels by hand (50-100 polygons)")
        logger.info("")
        logger.info("Fine-tuning template ready. Provide training data to proceed.")

    except ImportError as exc:
        logger.error("Required packages not installed: %s", exc)
        logger.error("Install with: pip install terratorch torch")
        logger.info("")
        logger.info("For Colab, run:")
        logger.info("  !pip install terratorch torch torchvision")


if __name__ == "__main__":
    main()
