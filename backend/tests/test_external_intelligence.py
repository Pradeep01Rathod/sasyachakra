from unittest.mock import MagicMock, patch

import httpx

from app.services.firms_service import FIRMSServiceError, parse_firms_csv
from tests.conftest import seed_standard_scenario


SAMPLE_FIRMS_CSV = (
    "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,"
    "instrument,confidence,version,bright_ti5,frp,daynight\n"
    "30.281,75.872,330.2,0.4,0.4,2026-11-05,0815,N20,VIIRS,h,2.0NRT,295.1,18.4,D\n"
    "30.310,75.910,320.5,0.4,0.4,2026-11-05,0816,N20,VIIRS,n,2.0NRT,291.0,9.2,D\n"
)

EMPTY_FIRMS_CSV = (
    "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,"
    "instrument,confidence,version,bright_ti5,frp,daynight\n"
)


def test_firms_csv_parsing():
    rows = parse_firms_csv(SAMPLE_FIRMS_CSV, "VIIRS_NOAA20_NRT")
    assert len(rows) == 2
    assert rows[0]["confidence"] == "high"
    assert rows[0]["frp_mw"] == 18.4
    assert rows[1]["confidence"] == "nominal"


def test_satellite_sync_distinguishes_empty_and_error(client):
    # 1. Valid empty response
    empty_resp = MagicMock()
    empty_resp.status_code = 200
    empty_resp.text = EMPTY_FIRMS_CSV

    with patch("app.services.firms_service.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.return_value = empty_resp
        sync_empty = client.post("/api/satellite/sync?days=3")
        assert sync_empty.status_code == 200
        assert sync_empty.json()["status"] == "empty"
        assert sync_empty.json()["received_hotspots"] == 0

    # 2. Valid non-empty response + duplicate-safe second sync
    ok_resp = MagicMock()
    ok_resp.status_code = 200
    ok_resp.text = SAMPLE_FIRMS_CSV

    with patch("app.services.firms_service.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.return_value = ok_resp
        sync1 = client.post("/api/satellite/sync?days=3")
        assert sync1.status_code == 200
        assert sync1.json()["new_hotspots"] == 2

        sync2 = client.post("/api/satellite/sync?days=3")
        assert sync2.status_code == 200
        assert sync2.json()["new_hotspots"] == 0
        assert sync2.json()["duplicate_hotspots"] == 2

    # 3. External timeout / failure
    with patch("app.services.firms_service.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.side_effect = httpx.TimeoutException(
            "Timed out"
        )
        fail = client.post("/api/satellite/sync?days=3")
        assert fail.status_code == 502


def test_weather_live_cache_and_unavailable(client):
    weather_payload = {
        "hourly": {
            "time": ["2026-11-05T00:00", "2026-11-05T01:00", "2026-11-05T02:00"],
            "temperature_2m": [22.0, 21.5, 21.0],
            "precipitation_probability": [10, 85, 20],
            "precipitation": [0.0, 4.2, 0.0],
            "wind_speed_10m": [12.0, 18.0, 10.0],
            "wind_direction_10m": [280, 270, 260],
        }
    }
    ok_resp = MagicMock()
    ok_resp.status_code = 200
    ok_resp.json.return_value = weather_payload

    with patch("app.services.weather_service.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.return_value = ok_resp
        live = client.get("/api/weather/forecast?horizon_hours=6")
        assert live.status_code == 200
        data = live.json()
        assert data["source_status"] == "live"
        assert data["disruption_flags"]["restricted_hours"] == [1]

    # Second call within TTL uses cache without calling httpx
    cached = client.get("/api/weather/forecast?horizon_hours=6")
    assert cached.status_code == 200
    assert cached.json()["source_status"] == "cached"

    # Force refresh on provider failure reports unavailable honestly
    with patch("app.services.weather_service.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.side_effect = httpx.ConnectError(
            "No network"
        )
        unavail = client.get("/api/weather/forecast?horizon_hours=6&force_refresh=true")
        assert unavail.status_code == 200
        assert unavail.json()["source_status"] == "unavailable"


def test_routing_matrix_osrm_fallback_and_harvest_estimation(client, db_session):
    seed_standard_scenario(db_session)

    # Routing falls back cleanly when OSRM fails
    with patch("app.services.routing_service.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.side_effect = httpx.ConnectError(
            "OSRM down"
        )
        rm = client.post(
            "/api/routing/matrix",
            json={
                "origins": [{"id": "o1", "latitude": 30.26, "longitude": 75.85}],
                "destinations": [{"id": "d1", "latitude": 30.35, "longitude": 75.92}],
                "speed_kmph": 40,
                "use_osrm": True,
            },
        )
        assert rm.status_code == 200
        assert rm.json()["distance_source"] == "haversine_road_factor"
        assert rm.json()["fallback_used"] is True

    # Harvest estimation: sentinel2 without credentials or NDVI rejected honestly
    bad_s2 = client.post(
        "/api/harvest/estimate",
        json={"field_id": "field-a", "source_type": "sentinel2_l2a"},
    )
    assert bad_s2.status_code == 422

    # Manual farmer confirmation succeeds and distinguishes verified status
    ok_manual = client.post(
        "/api/harvest/estimate",
        json={
            "field_id": "field-a",
            "source_type": "manual_confirmed",
            "confirmed_residue_kg": 7600,
        },
    )
    assert ok_manual.status_code == 200
    assert ok_manual.json()["estimate"]["verified"] is True
    assert ok_manual.json()["estimate"]["confirmed_residue_kg"] == 7600
