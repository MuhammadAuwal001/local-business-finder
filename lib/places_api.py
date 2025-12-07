# lib/places_api.py
import os
import requests
from urllib.parse import urlencode
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.getenv("GOOGLE_API_KEY")

GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"
NEARBY_SEARCH_URL = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"
PLACE_DETAILS_URL = "https://maps.googleapis.com/maps/api/place/details/json"
PHOTO_URL = "https://maps.googleapis.com/maps/api/place/photo"

def geocode_location(location_text):
    """Return (lat, lng) for a location string, or None."""
    params = {"address": location_text, "key": API_KEY}
    r = requests.get(GEOCODE_URL, params=params, timeout=10)
    r.raise_for_status()
    data = r.json()
    if data.get("status") != "OK" or not data.get("results"):
        return None
    loc = data["results"][0]["geometry"]["location"]
    return loc["lat"], loc["lng"]

def build_photo_url(photo_reference, maxwidth=400):
    if not photo_reference:
        return None
    params = {"photoreference": photo_reference, "maxwidth": maxwidth, "key": API_KEY}
    return f"{PHOTO_URL}?{urlencode(params)}"

def nearby_search(lat, lng, place_type="restaurant", radius=2000, keyword=None):
    """Return list of places (basic fields)."""
    params = {
        "location": f"{lat},{lng}",
        "radius": radius,
        "type": place_type,
        "key": API_KEY,
    }
    if keyword:
        params["keyword"] = keyword
    r = requests.get(NEARBY_SEARCH_URL, params=params, timeout=10)
    r.raise_for_status()
    data = r.json()
    if data.get("status") not in ("OK", "ZERO_RESULTS"):
        raise RuntimeError(f"Places API error: {data.get('status')}")
    places = []
    for p in data.get("results", []):
        places.append({
            "place_id": p.get("place_id"),
            "name": p.get("name"),
            "rating": p.get("rating"),
            "user_ratings_total": p.get("user_ratings_total"),
            "vicinity": p.get("vicinity"),
            "lat": p["geometry"]["location"]["lat"],
            "lng": p["geometry"]["location"]["lng"],
            "photo_url": build_photo_url(p["photos"][0]["photo_reference"]) if p.get("photos") else None,
            "types": p.get("types", []),
            "maps_url": f"https://www.google.com/maps/search/?api=1&query={p.get('name')}&query_place_id={p.get('place_id')}"
        })
    return places

def place_details(place_id, fields=None):
    """Return place details; fields is a comma-separated string of fields to request."""
    params = {"place_id": place_id, "key": API_KEY}
    if fields:
        params["fields"] = fields
    r = requests.get(PLACE_DETAILS_URL, params=params, timeout=10)
    r.raise_for_status()
    data = r.json()
    if data.get("status") != "OK":
        return None
    return data.get("result", {})
