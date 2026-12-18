"""Step 6: pluggable live AIS sources.

Every source is an async generator that yields the SAME normalized dict:
    {"source", "mmsi", "ts", "lat", "lon", "sog", "cog", "heading", "nav_stat", "payload"}
The worker doesn't care where ships come from. To switch provider later (e.g. aisstream.io
for Hamburg once sign-ups reopen), add one function here and change AIS_SOURCE in .env.
"""
import json
import ssl
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timezone

import aiomqtt

# --- Digitraffic (Finnish Transport Infrastructure Agency) --------------------------------
# Open data, CC BY 4.0, no key. MQTT over secure WebSocket. Coverage: Finnish waters / Baltic.
DIGITRAFFIC_HOST = "meri.digitraffic.fi"
DIGITRAFFIC_TOPIC = "vessels-v2/+/location"     # '+' = any ship (wildcard for the MMSI)


async def digitraffic_stream() -> AsyncIterator[dict]:
    """Open one long-lived connection and yield every position as it arrives."""
    async with aiomqtt.Client(
        hostname=DIGITRAFFIC_HOST,
        port=443,
        transport="websockets",
        websocket_path="/mqtt",
        tls_context=ssl.create_default_context(),
        identifier=f"supply-chain-radar-{uuid.uuid4()}",   # a unique, named client id
        keepalive=60,
    ) as client:
        await client.subscribe(DIGITRAFFIC_TOPIC)
        async for message in client.messages:
            # topic looks like: vessels-v2/230123456/location  -> the MMSI is the middle part
            mmsi = int(message.topic.value.split("/")[1])
            data = json.loads(message.payload)
            if data.get("lat") is None or data.get("lon") is None:
                continue
            yield {
                "source": "digitraffic",
                "mmsi": mmsi,
                "ts": datetime.fromtimestamp(data["time"], tz=timezone.utc),  # epoch seconds
                "lat": data["lat"],
                "lon": data["lon"],
                "sog": data.get("sog"),
                "cog": data.get("cog"),
                "heading": data.get("heading"),
                "nav_stat": data.get("navStat"),
                "payload": data,
            }


# --- Registry: add new providers here -------------------------------------------------------
SOURCES = {
    "digitraffic": digitraffic_stream,
    # "aisstream": aisstream_stream,   # Hamburg / Rotterdam, if aisstream.io sign-ups reopen
}
