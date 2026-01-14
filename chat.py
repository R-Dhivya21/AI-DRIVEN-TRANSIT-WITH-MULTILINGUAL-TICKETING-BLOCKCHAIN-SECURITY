import streamlit as st
st.set_page_config(page_title="Terravia Smart Transit", layout="centered")

import pandas as pd
import folium
import random
from datetime import datetime
from io import BytesIO
import qrcode
import base64
from math import radians, sin, cos, sqrt, atan2
import os
import openrouteservice
from openrouteservice import convert
from geopy.geocoders import Nominatim

@st.cache
def load_data():
    routes_df = pd.read_excel("bus_routes (1).xlsx")
    geo_df = pd.read_csv("geocoded_bus_stands.csv")
    geo_df.columns = [col.lower().strip() for col in geo_df.columns]
    stop_col = "unique route name"
    return routes_df, geo_df, stop_col

routes_df, geo_df, stop_col = load_data()

def build_routes(routes_df):
    routes = {}
    for _, row in routes_df.iterrows():
        route_no = str(row["Route"]).strip()
        stops = [s.strip() for s in row["Stops"].split(",")]
        routes[route_no] = stops
    return routes

routes = build_routes(routes_df)

def haversine(lat1, lon1, lat2, lon2):
    R = 6371
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
    return 2 * R * atan2(sqrt(a), sqrt(1 - a))

def find_routes_with_metrics(src, dest):
    options = []
    avg_speed_kmph = 25
    buffer_min_per_stop = 2

    for route_no, stops in routes.items():
        if src in stops and dest in stops:
            si, di = stops.index(src), stops.index(dest)
            if si < di:
                segment = stops[si:di+1]
                total_dist = 0
                for i in range(len(segment)-1):
                    s1 = geo_df[geo_df[stop_col].str.upper() == segment[i].upper()]
                    s2 = geo_df[geo_df[stop_col].str.upper() == segment[i+1].upper()]
                    if not s1.empty and not s2.empty:
                        d = haversine(s1.iloc[0]["latitude"], s1.iloc[0]["longitude"],
                                      s2.iloc[0]["latitude"], s2.iloc[0]["longitude"])
                        total_dist += d
                eta = (total_dist / avg_speed_kmph) * 60 + (len(segment) - 1) * buffer_min_per_stop
                options.append((route_no, segment, total_dist, int(eta)))
    return sorted(options, key=lambda x: x[3])[:3]

def format_eta(minutes):
    return f"{minutes//60} hr {minutes%60} mins" if minutes >= 60 else f"{minutes} mins"

def generate_upi_qr(upi_id, amount):
    upi_url = f"upi://pay?pa={upi_id}&pn=Terravia BiggyBank&am={amount}&cu=INR"
    qr = qrcode.make(upi_url)
    buffer = BytesIO()
    qr.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode()
    return encoded

def generate_map(routes_list, best_route, geo_df, stop_col):
    api_key = "5b3ce3597851110001cf624851c84bca74a54f83a0630e5b183e1ea9"  # Replace with your OpenRouteService API key
    client = openrouteservice.Client(key=api_key)

    start_stop = best_route[1][0]
    end_stop = best_route[1][-1]

    geolocator = Nominatim(user_agent="smart-transit")
    start_location = geolocator.geocode(start_stop + ", Chennai")
    end_location = geolocator.geocode(end_stop + ", Chennai")

    if not start_location or not end_location:
        print("❌ Start or End stop not found via geolocation.")
        return None, None

    start_coords = [start_location.longitude, start_location.latitude]
    end_coords = [end_location.longitude, end_location.latitude]

    route = client.directions(
        coordinates=[start_coords, end_coords],
        profile='driving-car',
        format='geojson',
        alternative_routes={"share_factor": 0.6, "target_count": 3},
        optimize_waypoints=True
    )

    fmap = folium.Map(location=[start_coords[1], start_coords[0]], zoom_start=11, tiles="OpenStreetMap")

    # First route (Optimized in Green with source and destination markers)
    folium.Marker([start_coords[1], start_coords[0]], icon=folium.Icon(icon="bus", prefix='fa')).add_to(fmap)
    folium.Marker([end_coords[1], end_coords[0]], icon=folium.Icon(icon="user", prefix='fa')).add_to(fmap)

    for idx, r in enumerate(route['features']):
        color = "green" if idx == 0 else "red"
        folium.GeoJson(r, name=f"Route {idx+1}", style_function=lambda x, color=color: {
            'color': color, 'weight': 5, 'opacity': 0.7
        }).add_to(fmap)

    folium.LayerControl().add_to(fmap)

    map_file = "route_summary_map.html"
    fmap.save(map_file)
    return map_file, route

# ---------------- UI ---------------- #
st.markdown("<h2 style='text-align:center;color:white;'>🚌 SMART TRANSIT BOOKING - TERRAVIA 🚌</h2>", unsafe_allow_html=True)

col1, col2, col3 = st.columns(3)
with col1:
    date = st.date_input("📅 Date", datetime.now().date())
with col2:
    name = st.text_input("👤 Passenger Name")
with col3:
    count = st.number_input("👥 No. of Passengers", min_value=1, value=1)

src = st.text_input("🚌 Origin")
dest = st.text_input("📍 Destination")

show_payment = all([name.strip(), src.strip(), dest.strip()])
if "fare_fixed" not in st.session_state:
    st.session_state.fare_fixed = False
if show_payment and not st.session_state.fare_fixed:
    st.session_state.fare = random.randint(15, 30) * count
    st.session_state.qr_code = generate_upi_qr("dhivya182@axl", st.session_state.fare)
    st.session_state.fare_fixed = True

if st.session_state.fare_fixed:
    st.image(f"data:image/png;base64,{st.session_state.qr_code}", caption=f"Scan & Pay ₹{st.session_state.fare}", width=150)
    paid = st.checkbox("✅ I have completed the payment")
else:
    paid = False
    st.info("Please fill all fields to see QR code.")

if not paid:
    if st.button("✅ Proceed to Payment"):
        st.info("Please complete the payment and check the box above.")
else:
    if st.button("🎟 Generate E-Ticket"):
        if not all([name.strip(), src.strip(), dest.strip(), paid]):
            st.error("❌ Fill all details and complete payment first")
        else:
            results = find_routes_with_metrics(src, dest)
            if not results:
                st.warning("❌ No route available.")
            else:
                best = results[0]
                map_path, route = generate_map(results, best, geo_df, stop_col)

                st.success("✅ E-Ticket generated successfully!")
                st.markdown(f"<div style='background:black;padding:20px;color:white;'>", unsafe_allow_html=True)
                st.markdown(f"### 🎫 E-Ticket")
                st.markdown(f"**Date:** {date}<br>**Passenger:** {name}<br>**From:** {src}<br>**To:** {dest}<br>**Passengers:** {count}", unsafe_allow_html=True)

                st.markdown("---")
                st.markdown(f"### 🛣 Summary of Routes")

                for idx, (r_no, stops, dist, eta) in enumerate(results):
                    distance_km = route['features'][idx]['properties']['summary']['distance'] / 1000
                    duration_min = route['features'][idx]['properties']['summary']['duration'] / 60
                    stops_str = ' ➝ '.join(stops)
                    style = "color:green;font-weight:bold;" if idx == 0 else "color:red;"
                    st.markdown(
                        f"<div style='{style}'>Route {idx+1}: {stops_str}<br>Distance: {round(distance_km,2)} km | ETA: {round(duration_min,2)} min</div><br>",
                        unsafe_allow_html=True
                    )

                st.markdown(f"[🗺 View Map]({map_path})", unsafe_allow_html=True)
                st.markdown("</div>", unsafe_allow_html=True)
