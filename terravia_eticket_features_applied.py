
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
    fmap = folium.Map(location=[13.0827, 80.2707], zoom_start=12)
    for route_no, stops, _, _ in routes_list:
        color = "green" if route_no == best_route[0] else "red"
        coords = []
        for i, stop in enumerate(stops):
            match = geo_df[geo_df[stop_col].str.upper() == stop.upper()]
            if not match.empty:
                lat, lon = match.iloc[0]['latitude'], match.iloc[0]['longitude']
                coords.append((lat, lon))
                if route_no == best_route[0]:
                    # Use a number emoji marker using DivIcon for visible inline marker
                    folium.Marker(
                        location=[lat, lon],
                        icon=folium.DivIcon(html=f"""
                            <div style='font-size: 12pt; color: white; background-color: green; border-radius: 50%; width: 28px; height: 28px; display: flex; align-items: center; justify-content: center;'>
                                {i+1}
                            </div>"""),
                        popup=stop
                    ).add_to(fmap)
                else:
                    icon = "bus" if i == 0 else "user" if i == len(stops)-1 else "info-sign"
                    folium.Marker([lat, lon], icon=folium.Icon(color="blue", icon=icon, prefix="fa")).add_to(fmap)
        if coords:
            folium.PolyLine(coords, color=color, weight=5, tooltip=f"Route {route_no}").add_to(fmap)
    map_file = "view_map.html"
    fmap.save(map_file)
    return map_file

# UI remains unchanged...
# (No update to bottom code block as your latest request was about map icon styling only)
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
                map_path = generate_map(results, best, geo_df, stop_col)

                st.success("✅ E-Ticket generated successfully!")
                st.markdown(f"<div style='background:black;padding:20px;color:white;'>", unsafe_allow_html=True)
                st.markdown(f"### 🎫 E-Ticket")
                st.markdown(f"**Date:** {date}<br>**Passenger:** {name}<br>**From:** {src}<br>**To:** {dest}<br>**Passengers:** {count}", unsafe_allow_html=True)

                st.markdown("---")
                st.markdown(f"### 🛣 Summary of Routes")
                for idx, (r_no, stops, dist, eta) in enumerate(results):
                    style = "color:lightgreen;" if r_no == best[0] else "color:white;"
                    st.markdown(f"<div style='{style}'>Route {r_no}: {' ➝ '.join(stops)}<br>ETA: {format_eta(eta)} | Distance: {round(dist,2)} km</div><br>", unsafe_allow_html=True)

                st.markdown(f"[🗺 View Map]({map_path})", unsafe_allow_html=True)
                st.markdown("</div>", unsafe_allow_html=True)
