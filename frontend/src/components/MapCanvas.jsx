import { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet-draw';

/**
 * PlantDense — MapCanvas Component.
 * Full-screen Leaflet map with dark tiles, polygon drawing, and place search.
 */
export default function MapCanvas({ onPolygonCreated, aoiPolygon, heatmapUrl, aoiBbox }) {
  const mapRef = useRef(null);
  const mapInstanceRef = useRef(null);
  const drawnItemsRef = useRef(null);
  const drawControlRef = useRef(null);
  const heatmapLayerRef = useRef(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [searching, setSearching] = useState(false);

  // Initialize map
  useEffect(() => {
    if (mapInstanceRef.current) return;

    const map = L.map(mapRef.current, {
      center: [20, 0],
      zoom: 3,
      zoomControl: true,
      attributionControl: true,
    });

    // Satellite tile layer
    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
      attribution: 'Tiles &copy; Esri &mdash; Source: Esri, i-cubed, USDA, USGS, AEX, GeoEye, Getmapping, Aerogrid, IGN, IGP, UPR-EGP, and the GIS User Community',
      maxZoom: 19,
    }).addTo(map);

    // Drawing layer
    const drawnItems = new L.FeatureGroup();
    map.addLayer(drawnItems);
    drawnItemsRef.current = drawnItems;

    // Draw control
    const drawControl = new L.Control.Draw({
      position: 'topright',
      draw: {
        polygon: {
          allowIntersection: false,
          shapeOptions: {
            color: '#2d8a4e',
            weight: 2,
            fillColor: '#2d8a4e',
            fillOpacity: 0.15,
          },
        },
        polyline: false,
        circle: false,
        rectangle: {
          shapeOptions: {
            color: '#2d8a4e',
            weight: 2,
            fillColor: '#2d8a4e',
            fillOpacity: 0.15,
          },
        },
        marker: false,
        circlemarker: false,
      },
      edit: {
        featureGroup: drawnItems,
        remove: true,
      },
    });
    map.addControl(drawControl);
    drawControlRef.current = drawControl;

    // Listen for polygon creation
    map.on(L.Draw.Event.CREATED, (e) => {
      drawnItems.clearLayers();
      drawnItems.addLayer(e.layer);

      const geojson = e.layer.toGeoJSON();
      if (onPolygonCreated) {
        onPolygonCreated(geojson.geometry);
      }
    });

    map.on(L.Draw.Event.DELETED, () => {
      if (onPolygonCreated) onPolygonCreated(null);
    });

    mapInstanceRef.current = map;

    return () => {
      map.remove();
      mapInstanceRef.current = null;
    };
  }, []);

  // Update polygon callback
  useEffect(() => {
    const map = mapInstanceRef.current;
    if (!map) return;

    map.off(L.Draw.Event.CREATED);
    map.on(L.Draw.Event.CREATED, (e) => {
      drawnItemsRef.current.clearLayers();
      drawnItemsRef.current.addLayer(e.layer);
      const geojson = e.layer.toGeoJSON();
      if (onPolygonCreated) onPolygonCreated(geojson.geometry);
    });
  }, [onPolygonCreated]);

  // Display heatmap overlay
  useEffect(() => {
    const map = mapInstanceRef.current;
    if (!map) return;

    if (heatmapLayerRef.current) {
      map.removeLayer(heatmapLayerRef.current);
      heatmapLayerRef.current = null;
    }

    if (heatmapUrl && aoiBbox) {
      const bounds = [
        [aoiBbox[1], aoiBbox[0]], // SW
        [aoiBbox[3], aoiBbox[2]], // NE
      ];
      const overlay = L.imageOverlay(heatmapUrl, bounds, { opacity: 0.7 });
      overlay.addTo(map);
      heatmapLayerRef.current = overlay;
    }
  }, [heatmapUrl, aoiBbox]);

  // Fit to AOI bounds
  useEffect(() => {
    const map = mapInstanceRef.current;
    if (!map || !aoiBbox) return;

    const bounds = [
      [aoiBbox[1], aoiBbox[0]],
      [aoiBbox[3], aoiBbox[2]],
    ];
    map.fitBounds(bounds, { padding: [50, 50], maxZoom: 15 });
  }, [aoiBbox]);

  // Place search
  const handleSearch = async () => {
    if (!searchQuery.trim()) return;
    setSearching(true);

    try {
      const res = await fetch(
        `https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(searchQuery)}&limit=1`
      );
      const data = await res.json();

      if (data.length > 0) {
        const { lat, lon, boundingbox } = data[0];
        const map = mapInstanceRef.current;
        if (map) {
          if (boundingbox) {
            map.fitBounds([
              [parseFloat(boundingbox[0]), parseFloat(boundingbox[2])],
              [parseFloat(boundingbox[1]), parseFloat(boundingbox[3])],
            ]);
          } else {
            map.setView([parseFloat(lat), parseFloat(lon)], 13);
          }
        }
      }
    } catch (err) {
      console.error('Search failed:', err);
    } finally {
      setSearching(false);
    }
  };

  return (
    <div style={{ position: 'relative', width: '100%', height: '100%' }}>
      {/* Search bar overlay */}
      <div style={{
        position: 'absolute',
        top: 16,
        left: 16,
        zIndex: 1000,
        display: 'flex',
        gap: 8,
      }}>
        <input
          id="map-search-input"
          type="text"
          className="input-field"
          placeholder="Search a place..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
          style={{
            width: 280,
            background: 'rgba(15, 23, 41, 0.9)',
            backdropFilter: 'blur(12px)',
            boxShadow: '0 4px 20px rgba(0,0,0,0.4)',
          }}
        />
        <button
          id="map-search-btn"
          className="btn btn-primary btn-sm"
          onClick={handleSearch}
          disabled={searching}
          style={{ boxShadow: '0 4px 20px rgba(0,0,0,0.4)' }}
        >
          {searching ? '...' : '🔍'}
        </button>
      </div>

      <div ref={mapRef} style={{ width: '100%', height: '100%' }} />
    </div>
  );
}
