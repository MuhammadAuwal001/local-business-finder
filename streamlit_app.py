"""
streamlit_app.py

Local Business Finder - Streamlit front-end

Features in this file:
- Loads API key safely from .env
- Location input (manual)
- "Strict" vs "Broad" search modes to improve category accuracy
- Radius & result limit controls
- Caching for geocoding & places queries
- Distance calculation & sorting by rating/distance
- Displays results with photo (if available), rating, address
- "Open in Google Maps" and "Get directions" links
- Clear error handling and helpful messages

Note: This file uses lib.places_api.geocode_location and lib.places_api.nearby_search.
Make sure lib/places_api.py exists and API_KEY is set in .env.
"""

import os
import math
import urllib.parse
import streamlit as st
from dotenv import load_dotenv
from lib.places_api import geocode_location, nearby_search, build_photo_url

# Load environment variables from .env
load_dotenv()
API_KEY = os.getenv("GOOGLE_API_KEY")

# ---------- Page config ----------
st.set_page_config(page_title="Local Business Finder", layout="wide")
st.title("Local Business Finder 🔎")

# ---------- Utility functions ----------

def haversine_distance(lat1, lon1, lat2, lon2):
    """
    Compute great-circle distance between two points (meters).
    Uses haversine formula; lat/lon expected in decimal degrees.
    """
    R = 6371000  # Earth radius in meters
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

@st.cache_data(show_spinner=False)
def cached_geocode(location_text):
    """Wrapper around geocode_location with caching for repeated lookups."""
    return geocode_location(location_text)

@st.cache_data(show_spinner=False)
def cached_nearby(lat, lng, place_type, radius, keyword):
    """Wrapper around nearby_search with caching to reduce API calls."""
    return nearby_search(lat, lng, place_type=place_type, radius=radius, keyword=keyword)

def google_maps_search_url(name_or_address, place_id=None):
    """Return a Google Maps search URL. If place_id provided, use query_place_id for more accurate link."""
    if place_id:
        return f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(name_or_address)}&query_place_id={place_id}"
    return f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(name_or_address)}"

def google_directions_url(origin_lat, origin_lng, dest_lat, dest_lng, travel_mode="driving"):
    """
    Return Google Maps Directions URL that opens directions from origin to destination.
    travel_mode can be driving, walking, bicycling, transit.
    """
    origin = f"{origin_lat},{origin_lng}"
    destination = f"{dest_lat},{dest_lng}"
    return f"https://www.google.com/maps/dir/?api=1&origin={urllib.parse.quote(origin)}&destination={urllib.parse.quote(destination)}&travelmode={travel_mode}"

# ---------- Sidebar: search controls ----------
with st.sidebar:
    st.header("Search options")

    # Quick API key check
    if not API_KEY:
        st.error("API Key NOT found. Put GOOGLE_API_KEY in .env and restart.")
    else:
        # Only show small portion of key to avoid full exposure
        st.write("API Key Loaded:", f"{API_KEY[:8]}{'*' * 8}")

    # Location input
    location_text = st.text_input("Location (city, address, or landmark)", value="NCAIR HQ, Abuja", help="Type a place name or full address")
    # Category selection; you can expand this list
    place_type = st.selectbox(
        "Category (primary)",
        ["accounting", "airport", "amusement_park", "aquarium", "art_gallery",
        "atm", "bakery", "bank", "bar", "beauty_salon", "bicycle_store",
        "book_store", "bowling_alley", "bus_station", "cafe", "campground",
        "car_dealer", "car_rental", "car_repair", "car_wash", "casino",
        "cemetery", "church", "city_hall", "clothing_store", "convenience_store",
        "courthouse", "dentist", "department_store", "doctor", "drugstore",
        "electrician", "electronics_store", "embassy", "fire_station", "florist",
        "funeral_home", "furniture_store", "gas_station", "gym", "hair_care",
        "hardware_store", "hindu_temple", "home_goods_store", "hospital",
        "insurance_agency", "jewelry_store", "laundry", "lawyer", "library",
        "light_rail_station", "liquor_store", "local_government_office",
        "locksmith", "lodging", "meal_delivery", "meal_takeaway", "mosque",
        "movie_rental", "movie_theater", "moving_company", "museum",
        "night_club", "painter", "park", "parking", "pet_store", "pharmacy",
        "physiotherapist", "plumber", "police", "post_office", "real_estate_agency",
        "restaurant", "roofing_contractor", "rv_park", "school", "shoe_store",
        "shopping_mall", "spa", "stadium", "storage", "store", "subway_station",
        "supermarket", "synagogue", "taxi_stand", "tourist_attraction",
        "train_station", "transit_station", "travel_agency", "university",
        "veterinary_care", "zoo"]
    )
    keyword = st.text_input("Keyword (optional)", value="", help="Optional keyword to refine search (e.g., 'italian', '24 hours')")
    radius = st.slider("Radius (meters)", min_value=500, max_value=50000, value=2000, step=500)
    limit = st.slider("Max results", min_value=5, max_value=30, value=12)
    # Search accuracy controls
    st.subheader("Search accuracy")
    search_mode = st.radio("Mode", options=["Broad", "Strict"], help="Strict mode filters results to those matching the selected category exactly (better accuracy, fewer results). Broad mode returns more results but may include nearby categories.")
    st.markdown("---")
    st.subheader("Sort & Map")
    sort_by = st.selectbox("Sort results by", options=["distance", "rating"], index=0)
    show_map = st.checkbox("Show map (simple)", value=True)
    show_photo = st.checkbox("Show photos", value=True)
    st.button("Search", key="search_btn")  # a button that will be read later on page run

# Note: streamlit re-runs script top-to-bottom each interaction. We'll use a manual "Search" trigger below.

# ---------- Main content ----------
st.write("---")
st.subheader("Search for nearby businesses")

# If no API key: bail out early with a friendly message
if not API_KEY:
    st.error("Please add your Google API key to the .env file (GOOGLE_API_KEY) and restart the app.")
    st.stop()

# Show current inputs (helpful)
st.write("Location:", location_text or "(empty)")
st.write("Category:", place_type)
if keyword:
    st.write("Keyword:", keyword)
st.write(f"Radius: {radius} m   •   Max results: {limit}   •   Mode: {search_mode}   •   Sort by: {sort_by}")

# The "Search" action — detect if the button was pressed (using session_state)
if st.session_state.get("search_btn") or st.button("Search now"):
    # Validate location_text
    if not location_text or not location_text.strip():
        st.error("Please enter a location (city or address) before searching.")
    else:
        # Geocode the location (cached)
        with st.spinner("Geocoding your location..."):
            coords = cached_geocode(location_text)
        if not coords:
            st.error("Could not geocode the location. Please check your API key, billing, and that the location is valid.")
        else:
            lat, lng = coords
            st.success(f"📍 Location found: ({lat:.7f}, {lng:.7f})")
            # Call Places Nearby Search (cached)
            with st.spinner("Searching for nearby businesses..."):
                try:
                    raw_places = cached_nearby(lat, lng, place_type, radius, keyword)
                except Exception as e:
                    st.error(f"Error calling Places API: {e}")
                    raw_places = []

            # If no raw results
            if not raw_places:
                st.warning("No places were returned by the API. Try increasing radius or using Broad mode.")
            else:
                # Improve accuracy: filter depending on mode
                filtered = []
                target = place_type.lower().strip() if place_type else None
                for p in raw_places:
                    # safety: skip entries with missing coords
                    if p.get("lat") is None or p.get("lng") is None:
                        continue

                    # Normalize types and name
                    types = [t.lower() for t in (p.get("types") or [])]
                    name = (p.get("name") or "").lower()
                    vicinity = (p.get("vicinity") or "").lower()

                    # Compute distance
                    dist = haversine_distance(lat, lng, p["lat"], p["lng"])
                    p["_distance_m"] = dist

                    # Strict mode: ensure the selected place_type appears in the types list OR keyword in name/types
                    if search_mode == "Strict":
                        matches_type = target in types
                        matches_keyword = keyword.strip().lower() and (keyword.strip().lower() in name or keyword.strip().lower() in " ".join(types))
                        if matches_type or matches_keyword:
                            filtered.append(p)
                        # else: drop it
                    else:
                        # Broad mode: include all but prefer ones that match type/keyword
                        filtered.append(p)

                # If strict mode returned nothing, fall back and notify user
                if search_mode == "Strict" and not filtered:
                    st.info("Strict mode returned no exact matches; showing Broad results instead.")
                    filtered = raw_places  # fallback to raw

                # Sort results
                if sort_by == "distance":
                    filtered.sort(key=lambda x: x.get("_distance_m", float("inf")))
                else:  # rating
                    # sort by rating desc, missing ratings go last; tie-breaker: distance
                    filtered.sort(key=lambda x: (-(x.get("rating") or 0), x.get("_distance_m", float("inf"))))

                # Limit number of results
                filtered = filtered[:limit]

                # Map display (simple st.map expects dataframe-like objects)
                if show_map:
                    try:
                        map_df = [{"lat": p["lat"], "lon": p["lng"], "name": p["name"]} for p in filtered]
                        st.map(map_df)
                    except Exception:
                        st.write("Map preview is unavailable in this environment.")

                # Display list of results as cards
                st.subheader("Results:")
                for p in filtered:
                    # Two-column layout: image | details
                    cols = st.columns([1, 3])
                    with cols[0]:
                        if show_photo and p.get("photo_url"):
                            # Show small thumbnail if available
                            try:
                                st.image(p["photo_url"], width=140)
                            except Exception:
                                st.write("No image")
                        else:
                            st.write("No image")

                    with cols[1]:
                        # Header: name + small details
                        name = p.get("name") or "Unknown"
                        st.markdown(f"### {name}")
                        # Address / vicinity
                        st.write(f"📍 Address: {p.get('vicinity') or 'N/A'}")
                        # Rating
                        rating = p.get("rating")
                        if rating:
                            st.write(f"⭐ Rating: {rating} — {p.get('user_ratings_total', 0)} reviews")
                        else:
                            st.write("⭐ Rating: N/A")
                        # Distance
                        dist_m = p.get("_distance_m")
                        if dist_m is not None:
                            # present metres <1000 as m, otherwise km
                            if dist_m < 1000:
                                st.write(f"📏 Distance: {int(dist_m)} m")
                            else:
                                st.write(f"📏 Distance: {dist_m/1000:.2f} km")

                        # Links: open in maps and directions
                        maps_url = p.get("maps_url") or google_maps_search_url(p.get("name") or p.get("vicinity"), p.get("place_id"))
                        directions_url = google_directions_url(lat, lng, p["lat"], p["lng"])
                        # Present as buttons/links
                        st.markdown(f"[Open in Google Maps]({maps_url})")
                        st.markdown(f"[Get directions]({directions_url})")

                        # Optional: show types/tags
                        types_display = ", ".join(p.get("types") or [])
                        if types_display:
                            st.write(f"🔖 Types: {types_display}")

                st.success(f"Displayed {len(filtered)} result(s).")

















































# """
# streamlit_app.py

# Local Business Finder - Streamlit front-end

# Features in this file:
# - Loads API key safely from .env
# - Location input (manual)
# - "Strict" vs "Broad" search modes to improve category accuracy
# - Radius & result limit controls
# - Caching for geocoding & places queries
# - Distance calculation & sorting by rating/distance
# - Displays results with photo (if available), rating, address
# - "Open in Google Maps" and "Get directions" links
# - Clear error handling and helpful messages

# Note: This file uses lib.places_api.geocode_location and lib.places_api.nearby_search.
# Make sure lib/places_api.py exists and API_KEY is set in .env.
# """

# import os
# import math
# import urllib.parse
# import streamlit as st
# from dotenv import load_dotenv
# from lib.places_api import geocode_location, nearby_search, build_photo_url

# # Load environment variables from .env
# load_dotenv()
# API_KEY = os.getenv("GOOGLE_API_KEY")

# # ---------- Page config ----------
# st.set_page_config(page_title="Local Business Finder", layout="wide")
# st.title("Local Business Finder 🔎")

# # ---------- Utility functions ----------

# def haversine_distance(lat1, lon1, lat2, lon2):
#     """
#     Compute great-circle distance between two points (meters).
#     Uses haversine formula; lat/lon expected in decimal degrees.
#     """
#     R = 6371000  # Earth radius in meters
#     phi1 = math.radians(lat1)
#     phi2 = math.radians(lat2)
#     dphi = math.radians(lat2 - lat1)
#     dlambda = math.radians(lon2 - lon1)
#     a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
#     c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
#     return R * c

# @st.cache_data(show_spinner=False)
# def cached_geocode(location_text):
#     """Wrapper around geocode_location with caching for repeated lookups."""
#     return geocode_location(location_text)

# @st.cache_data(show_spinner=False)
# def cached_nearby(lat, lng, place_type, radius, keyword):
#     """Wrapper around nearby_search with caching to reduce API calls."""
#     return nearby_search(lat, lng, place_type=place_type, radius=radius, keyword=keyword)

# def google_maps_search_url(name_or_address, place_id=None):
#     """Return a Google Maps search URL. If place_id provided, use query_place_id for more accurate link."""
#     if place_id:
#         return f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(name_or_address)}&query_place_id={place_id}"
#     return f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(name_or_address)}"

# def google_directions_url(origin_lat, origin_lng, dest_lat, dest_lng, travel_mode="driving"):
#     """
#     Return Google Maps Directions URL that opens directions from origin to destination.
#     travel_mode can be driving, walking, bicycling, transit.
#     """
#     origin = f"{origin_lat},{origin_lng}"
#     destination = f"{dest_lat},{dest_lng}"
#     return f"https://www.google.com/maps/dir/?api=1&origin={urllib.parse.quote(origin)}&destination={urllib.parse.quote(destination)}&travelmode={travel_mode}"

# # ---------- Sidebar: search controls ----------
# with st.sidebar:
#     st.header("Search options")

#     # Quick API key check
#     if not API_KEY:
#         st.error("API Key NOT found. Put GOOGLE_API_KEY in .env and restart.")
#     else:
#         # Only show small portion of key to avoid full exposure
#         st.write("API Key Loaded:", f"{API_KEY[:8]}{'*' * 8}")

#     # Location input
#     location_text = st.text_input("Location (city, address, or landmark)", value="Kano, Nigeria", help="Type a place name or full address")
#     # Category selection; you can expand this list
#     place_type = st.selectbox(
#         "Category (primary)",
#         ["restaurant", "cafe", "atm", "pharmacy", "bank", "hotel", "supermarket", "gas_station", "store", "bar", "hospital"]
#     )
#     keyword = st.text_input("Keyword (optional)", value="", help="Optional keyword to refine search (e.g., 'italian', '24 hours')")
#     radius = st.slider("Radius (meters)", min_value=500, max_value=50000, value=2000, step=500)
#     limit = st.slider("Max results", min_value=5, max_value=30, value=12)
#     # Search accuracy controls
#     st.subheader("Search accuracy")
#     search_mode = st.radio("Mode", options=["Broad", "Strict"], help="Strict mode filters results to those matching the selected category exactly (better accuracy, fewer results). Broad mode returns more results but may include nearby categories.")
#     st.markdown("---")
#     st.subheader("Sort & Map")
#     sort_by = st.selectbox("Sort results by", options=["distance", "rating"], index=0)
#     show_map = st.checkbox("Show map (simple)", value=True)
#     show_photo = st.checkbox("Show photos", value=True)
#     st.button("Search", key="search_btn")  # a button that will be read later on page run

# # Note: streamlit re-runs script top-to-bottom each interaction. We'll use a manual "Search" trigger below.

# # ---------- Main content ----------
# st.write("---")
# st.subheader("Search for nearby businesses")

# # If no API key: bail out early with a friendly message
# if not API_KEY:
#     st.error("Please add your Google API key to the .env file (GOOGLE_API_KEY) and restart the app.")
#     st.stop()

# # Show current inputs (helpful)
# st.write("Location:", location_text or "(empty)")
# st.write("Category:", place_type)
# if keyword:
#     st.write("Keyword:", keyword)
# st.write(f"Radius: {radius} m   •   Max results: {limit}   •   Mode: {search_mode}   •   Sort by: {sort_by}")

# # The "Search" action — detect if the button was pressed (using session_state)
# if st.session_state.get("search_btn") or st.button("Search now"):
#     # Validate location_text
#     if not location_text or not location_text.strip():
#         st.error("Please enter a location (city or address) before searching.")
#     else:
#         # Geocode the location (cached)
#         with st.spinner("Geocoding your location..."):
#             coords = cached_geocode(location_text)
#         if not coords:
#             st.error("Could not geocode the location. Please check your API key, billing, and that the location is valid.")
#         else:
#             lat, lng = coords
#             st.success(f"📍 Location found: ({lat:.7f}, {lng:.7f})")
#             # Call Places Nearby Search (cached)
#             with st.spinner("Searching for nearby businesses..."):
#                 try:
#                     raw_places = cached_nearby(lat, lng, place_type, radius, keyword)
#                 except Exception as e:
#                     st.error(f"Error calling Places API: {e}")
#                     raw_places = []

#             # If no raw results
#             if not raw_places:
#                 st.warning("No places were returned by the API. Try increasing radius or using Broad mode.")
#             else:
#                 # Improve accuracy: filter depending on mode
#                 filtered = []
#                 target = place_type.lower().strip() if place_type else None
#                 for p in raw_places:
#                     # safety: skip entries with missing coords
#                     if p.get("lat") is None or p.get("lng") is None:
#                         continue

#                     # Normalize types and name
#                     types = [t.lower() for t in (p.get("types") or [])]
#                     name = (p.get("name") or "").lower()
#                     vicinity = (p.get("vicinity") or "").lower()

#                     # Compute distance
#                     dist = haversine_distance(lat, lng, p["lat"], p["lng"])
#                     p["_distance_m"] = dist

#                     # Strict mode: ensure the selected place_type appears in the types list OR keyword in name/types
#                     if search_mode == "Strict":
#                         matches_type = target in types
#                         matches_keyword = keyword.strip().lower() and (keyword.strip().lower() in name or keyword.strip().lower() in " ".join(types))
#                         if matches_type or matches_keyword:
#                             filtered.append(p)
#                         # else: drop it
#                     else:
#                         # Broad mode: include all but prefer ones that match type/keyword
#                         filtered.append(p)

#                 # If strict mode returned nothing, fall back and notify user
#                 if search_mode == "Strict" and not filtered:
#                     st.info("Strict mode returned no exact matches; showing Broad results instead.")
#                     filtered = raw_places  # fallback to raw

#                 # Sort results
#                 if sort_by == "distance":
#                     filtered.sort(key=lambda x: x.get("_distance_m", float("inf")))
#                 else:  # rating
#                     # sort by rating desc, missing ratings go last; tie-breaker: distance
#                     filtered.sort(key=lambda x: (-(x.get("rating") or 0), x.get("_distance_m", float("inf"))))

#                 # Limit number of results
#                 filtered = filtered[:limit]

#                 # Map display (simple st.map expects dataframe-like objects)
#                 if show_map:
#                     try:
#                         map_df = [{"lat": p["lat"], "lon": p["lng"], "name": p["name"]} for p in filtered]
#                         st.map(map_df)
#                     except Exception:
#                         st.write("Map preview is unavailable in this environment.")

#                 # Display list of results as cards
#                 st.subheader("Results:")
#                 for p in filtered:
#                     # Two-column layout: image | details
#                     cols = st.columns([1, 3])
#                     with cols[0]:
#                         if show_photo and p.get("photo_url"):
#                             # Show small thumbnail if available
#                             try:
#                                 st.image(p["photo_url"], width=140)
#                             except Exception:
#                                 st.write("No image")
#                         else:
#                             st.write("No image")

#                     with cols[1]:
#                         # Header: name + small details
#                         name = p.get("name") or "Unknown"
#                         st.markdown(f"### {name}")
#                         # Address / vicinity
#                         st.write(f"📍 Address: {p.get('vicinity') or 'N/A'}")
#                         # Rating
#                         rating = p.get("rating")
#                         if rating:
#                             st.write(f"⭐ Rating: {rating} — {p.get('user_ratings_total', 0)} reviews")
#                         else:
#                             st.write("⭐ Rating: N/A")
#                         # Distance
#                         dist_m = p.get("_distance_m")
#                         if dist_m is not None:
#                             # present metres <1000 as m, otherwise km
#                             if dist_m < 1000:
#                                 st.write(f"📏 Distance: {int(dist_m)} m")
#                             else:
#                                 st.write(f"📏 Distance: {dist_m/1000:.2f} km")

#                         # Links: open in maps and directions
#                         maps_url = p.get("maps_url") or google_maps_search_url(p.get("name") or p.get("vicinity"), p.get("place_id"))
#                         directions_url = google_directions_url(lat, lng, p["lat"], p["lng"])
#                         # Present as buttons/links
#                         st.markdown(f"[Open in Google Maps]({maps_url})")
#                         st.markdown(f"[Get directions]({directions_url})")

#                         # Optional: show types/tags
#                         types_display = ", ".join(p.get("types") or [])
#                         if types_display:
#                             st.write(f"🔖 Types: {types_display}")

#                 st.success(f"Displayed {len(filtered)} result(s).")
