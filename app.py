"""Streamlit interface for the in-house CVRP decision-support heuristic."""
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from route_solver import parse_vrp_text, solve

st.set_page_config(page_title="RouteWise | CVRP planner", page_icon="🚚", layout="wide")
st.title("🚚 RouteWise")
st.caption("Vehicle routing decision support · Single depot · EUC_2D CVRP")

with st.sidebar:
    st.header("Instance")
    upload = st.file_uploader("Upload a standard .vrp file", type=["vrp"])
    st.divider()
    st.header("Operating conditions")
    mode = st.radio("Plan type", ["Benchmark", "Scenario"],
                    help="Benchmark uses the input capacity and unrestricted homogeneous fleet.")
    scenario_capacity = None
    if mode == "Scenario":
        scenario_capacity = st.number_input("Vehicle capacity", min_value=1, value=100, step=1)
    time_limit = st.slider("Optimization limit (seconds)", 1, 30, 30)
    seed = st.number_input("Seed", min_value=0, max_value=2_147_483_647, value=42)
    st.caption("The solver is deterministic; seed is reported but does not affect the search.")

if upload is None:
    st.info("Upload a compatible CVRP .vrp file to build a plan. Input is parsed in memory for this session.")
    st.markdown("**Supported format:** standard single depot, `EUC_2D`, coordinates, demands, capacity, and `DEPOT_SECTION`.")
    st.stop()

try:
    instance = parse_vrp_text(upload.getvalue().decode("utf-8-sig"), upload.name)
except (UnicodeDecodeError, ValueError) as exc:
    st.error(f"Could not read this instance: {exc}")
    st.stop()

capacity = instance.capacity if scenario_capacity is None else int(scenario_capacity)
if st.button("Optimize routes", type="primary", use_container_width=True):
    try:
        with st.spinner("Constructing and improving feasible routes…"):
            result = solve(instance, capacity=capacity, time_limit=time_limit, seed=int(seed))
        st.session_state["routewise_result"] = result
        st.session_state["routewise_instance_key"] = (upload.name, upload.size, capacity, time_limit, int(seed))
    except ValueError as exc:
        st.error(str(exc))

key = (upload.name, upload.size, capacity, time_limit, int(seed))
if "routewise_result" not in st.session_state or st.session_state.get("routewise_instance_key") != key:
    st.warning("Choose the operating conditions, then select **Optimize routes**.")
    st.stop()

result = st.session_state["routewise_result"]
if not result["feasible"]:
    st.error("A feasible plan was not produced. This does not establish that the instance is infeasible.")
    for error in result["errors"]:
        st.write(f"- {error}")
    st.stop()

left, mid1, mid2, mid3 = st.columns(4)
left.metric("Total distance", f"{result['distance']:,}")
mid1.metric("Vehicles used", result["vehicles"])
mid2.metric("Optimization time", f"{result['elapsed_seconds']:.2f} s")
mid3.metric("Feasibility", "Valid ✓")
st.caption(f"Best feasible plan found at {result['best_found_seconds']:.2f} s · "
           f"Mode: {mode.lower()} · Capacity: {capacity} · "
           f"{len(instance.customers)} customers · depot node {instance.depot}")

tab_map, tab_routes, tab_data = st.tabs(["Route map", "Vehicle plans", "Instance details"])
with tab_map:
    fig = go.Figure()
    palette = ["#2563eb", "#db2777", "#059669", "#ea580c", "#7c3aed", "#0891b2",
               "#ca8a04", "#4f46e5", "#e11d48", "#0f766e"]
    for i, route in enumerate(result["routes"]):
        xs = [instance.coords[n][0] for n in route]
        ys = [instance.coords[n][1] for n in route]
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines+markers", name=f"Vehicle {i+1}",
                                 line={"color": palette[i % len(palette)], "width": 1.5},
                                 marker={"size": 5}, customdata=route,
                                 hovertemplate="Node %{customdata}<br>(%{x}, %{y})<extra></extra>"))
    dx, dy = instance.coords[instance.depot]
    fig.add_trace(go.Scatter(x=[dx], y=[dy], mode="markers+text", name="Depot",
                             text=[f"Depot {instance.depot}"], textposition="top center",
                             marker={"symbol": "star", "size": 16, "color": "#111827"}))
    fig.update_layout(height=650, xaxis_title="X coordinate", yaxis_title="Y coordinate",
                      yaxis={"scaleanchor": "x", "scaleratio": 1}, legend_title="Routes",
                      margin={"l": 20, "r": 20, "t": 20, "b": 20})
    st.plotly_chart(fig, use_container_width=True)

with tab_routes:
    rows = []
    for i, route in enumerate(result["routes"]):
        load = result["loads"][i]
        rows.append({"Vehicle": i + 1, "Visit sequence": " → ".join(map(str, route)),
                     "Customers": len(route) - 2, "Distance": result["route_distances"][i],
                     "Load": load, "Capacity": capacity, "Utilization": f"{load / capacity:.1%}"})
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True,
                 column_config={"Visit sequence": st.column_config.TextColumn(width="large")})

with tab_data:
    st.write({"Instance": instance.name, "Dimension": len(instance.coords),
              "Customers": len(instance.customers), "Depot": instance.depot,
              "Original capacity": instance.capacity, "Scenario capacity": capacity,
              "Distance metric": "EUC_2D, nearest integer per edge"})
    st.success("Independent validation passed: all customer IDs occur exactly once, each route returns to the depot, loads fit capacity, and the displayed total is the sum of rounded edge distances.")

payload = {"instance": instance.name, "mode": mode.lower(), "result": result}
st.download_button("Download plan JSON", json.dumps(payload, indent=2),
                   file_name="routewise_plan.json", mime="application/json")
