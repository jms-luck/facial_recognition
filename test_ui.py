"""IBVAP — Streamlit Test Dashboard
Run: conda run -n adaface streamlit run test_ui.py
"""
import io
import time
import requests
import streamlit as st
from PIL import Image

API = "http://localhost:8000"

st.set_page_config(page_title="IBVAP Test UI", layout="wide")
st.title("IBVAP — Intelligent Border Video Analytics Platform")

tab_detect, tab_system, tab_cameras, tab_register, tab_personnel, tab_events, tab_alerts = st.tabs(
    ["Live Detection", "System Status", "Cameras", "Register Person (3-View)", "Personnel", "Events", "Alerts"]
)

# ─── Live Detection & Recognition ────────────────────────────────────────────
with tab_detect:
    st.header("Live Detection, Tracking & Recognition")

    # Get active cameras
    try:
        live_cams = requests.get(f"{API}/api/system/cameras", timeout=5).json()
        active_cams = [c for c in live_cams if c.get("connected")]
    except Exception:
        active_cams = []

    if not active_cams:
        st.warning("No active cameras connected. Add a camera with a valid RTSP stream first.")
    else:
        # Controls row
        col_cam, col_refresh, col_auto = st.columns([2, 1, 1])
        with col_cam:
            cam_ids = [c["camera_id"] for c in active_cams]
            selected_cam = st.selectbox("Camera", cam_ids, key="detect_cam")
        with col_refresh:
            st.button("Refresh", key="refresh_detect")
        with col_auto:
            auto_refresh = st.checkbox("Auto-refresh (2s)", value=False)

        cam_info = next((c for c in active_cams if c["camera_id"] == selected_cam), {})

        # ─── FPS & Stats Bar ─────────────────────────────────────────────
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("FPS", f"{cam_info.get('achieved_fps', 0):.1f}")
        m2.metric("Inference", f"{cam_info.get('last_infer_ms', 0):.1f} ms")
        m3.metric("Frames", f"{cam_info.get('frames_processed', 0)}")
        m4.metric("People", f"{cam_info.get('people_count', 0)}")
        m5.metric("Vehicles", f"{cam_info.get('vehicle_count', 0)}")

        # ─── Live Annotated Frame (full width) ───────────────────────────
        st.subheader("Live Feed — Detection + Tracking + FPS Overlay")
        try:
            resp = requests.get(f"{API}/api/cameras/{selected_cam}/annotated", timeout=5)
            if resp.status_code == 200:
                img = Image.open(io.BytesIO(resp.content))
                st.image(img, use_container_width=True)
            else:
                st.info(f"No frame available ({resp.status_code})")
        except Exception as e:
            st.error(f"Failed to get frame: {e}")

        # ─── Tracks Table ─────────────────────────────────────────────────
        tracks = []
        try:
            tracks = requests.get(f"{API}/api/cameras/{selected_cam}/tracks", timeout=5).json()
        except Exception:
            pass

        if tracks:
            st.subheader(f"Active Tracks ({len(tracks)})")

            # Build a clean table
            table_data = []
            for t in tracks:
                identity = t.get("identity") or ""
                id_score = t.get("identity_score", 0)
                plate = t.get("plate_number") or ""
                plate_conf = t.get("plate_confidence", 0)

                if identity and identity != "unknown":
                    recog_status = f"{identity} ({id_score:.2f})"
                elif identity == "unknown":
                    recog_status = f"UNKNOWN ({id_score:.2f})"
                else:
                    recog_status = "—"

                plate_status = f"{plate} ({plate_conf:.2f})" if plate else "—"

                bbox = t.get("bounding_box", [0, 0, 0, 0])
                table_data.append({
                    "Track": t.get("tracking_id", "?"),
                    "Type": t.get("category", "?").upper(),
                    "Score": f"{t.get('score', 0):.2f}",
                    "BBox": f"[{int(bbox[0])},{int(bbox[1])},{int(bbox[2])},{int(bbox[3])}]",
                    "Duration": f"{t.get('duration_sec', 0):.1f}s",
                    "Identity": recog_status,
                    "Plate (OCR)": plate_status,
                    "Direction": t.get("direction") or "—",
                })

            st.dataframe(table_data, use_container_width=True, hide_index=True)

            # ─── Recognition & OCR Log ────────────────────────────────────
            col_recog, col_anpr = st.columns(2)

            with col_recog:
                st.subheader("Face Recognition")
                person_tracks = [t for t in tracks if t.get("category") == "person"]
                for t in person_tracks:
                    identity = t.get("identity")
                    id_score = t.get("identity_score", 0)
                    tid = t.get("tracking_id", "?")
                    dur = t.get("duration_sec", 0)
                    if identity and identity != "unknown":
                        st.success(f"#{tid} [{dur:.0f}s] — **{identity}** (score: {id_score:.3f})")
                    elif identity == "unknown":
                        st.error(f"#{tid} [{dur:.0f}s] — **UNKNOWN PERSON** (score: {id_score:.3f})")
                    else:
                        st.info(f"#{tid} [{dur:.0f}s] — Pending recognition...")

            with col_anpr:
                st.subheader("ANPR / License Plate OCR")
                vehicle_tracks = [t for t in tracks if t.get("category") == "vehicle"]
                if vehicle_tracks:
                    for t in vehicle_tracks:
                        plate = t.get("plate_number")
                        plate_conf = t.get("plate_confidence", 0)
                        tid = t.get("tracking_id", "?")
                        dur = t.get("duration_sec", 0)
                        if plate:
                            st.success(f"#{tid} [{dur:.0f}s] — Plate: **`{plate}`** (conf: {plate_conf:.2f})")
                        else:
                            st.warning(f"#{tid} [{dur:.0f}s] — Reading plate...")
                else:
                    st.info("No vehicles detected")
        else:
            st.info("No active tracks on this camera")

        # Auto-refresh
        if auto_refresh:
            time.sleep(2)
            st.rerun()

# ─── System Status ────────────────────────────────────────────────────────────
with tab_system:
    st.header("System Status")
    col1, col2 = st.columns(2)

    with col1:
        if st.button("Refresh System Status"):
            pass
        try:
            status = requests.get(f"{API}/api/system/status", timeout=5).json()
            st.metric("CPU %", f"{status['cpu_percent']}%")
            st.metric("RAM %", f"{status['ram_percent']}%")
            st.metric("Active Cameras", f"{status['active_cameras']}/{status['total_cameras']}")
            st.metric("Avg Latency", f"{status['avg_latency_ms']} ms")
            st.metric("Queue Depth", status['queue_total_depth'])
            st.metric("Frames Dropped", status['queue_total_dropped'])
        except Exception as e:
            st.error(f"Cannot reach backend: {e}")

    with col2:
        st.subheader("Queue Status")
        try:
            queues = requests.get(f"{API}/api/system/queue-status", timeout=5).json()
            if queues:
                st.dataframe(queues, use_container_width=True)
            else:
                st.info("No queues active")
        except Exception as e:
            st.error(str(e))

# ─── Cameras ──────────────────────────────────────────────────────────────────
with tab_cameras:
    st.header("Cameras")

    cameras_db = []
    try:
        cameras_db = requests.get(f"{API}/api/cameras", timeout=5).json()
    except Exception as e:
        st.error(f"Failed to fetch cameras: {e}")

    st.subheader("All Registered Cameras")
    if cameras_db:
        st.dataframe(cameras_db, use_container_width=True)
    else:
        st.info("No cameras registered yet")

    st.subheader("Live Camera Status")
    try:
        cameras_live = requests.get(f"{API}/api/system/cameras", timeout=5).json()
        if cameras_live:
            st.dataframe(cameras_live, use_container_width=True)
        else:
            st.info("No active camera workers")
    except Exception as e:
        st.error(str(e))

    st.subheader("Camera Snapshots")
    if not cameras_db:
        st.info("No cameras to show snapshots for")
    else:
        num_cols = min(len(cameras_db), 3)
        cols = st.columns(num_cols)
        for i, cam in enumerate(cameras_db):
            with cols[i % num_cols]:
                st.caption(f"{cam['camera_id']} — {cam.get('location', '')}")
                try:
                    snap = requests.get(f"{API}/api/cameras/{cam['camera_id']}/snapshot", timeout=5)
                    if snap.status_code == 200:
                        img = Image.open(io.BytesIO(snap.content))
                        st.image(img, use_container_width=True)
                    else:
                        st.warning(f"No frame ({snap.status_code})")
                except Exception:
                    st.warning("Snapshot unavailable")

    st.subheader("Add Camera")
    with st.form("add_camera"):
        ac_id = st.text_input("Camera ID", placeholder="BOP01-CAM02")
        ac_name = st.text_input("Camera Name", placeholder="Gate Camera 2")
        ac_loc = st.text_input("Location", placeholder="North Gate")
        ac_url = st.text_input("RTSP URL", placeholder="rtsp://192.168.1.100:554/stream")
        ac_user = st.text_input("Username (optional)")
        ac_pass = st.text_input("Password (optional)", type="password")
        submitted = st.form_submit_button("Add Camera")
        if submitted and ac_id and ac_url:
            payload = {
                "camera_id": ac_id,
                "camera_name": ac_name or ac_id,
                "location": ac_loc or "",
                "rtsp_url": ac_url,
            }
            if ac_user:
                payload["username"] = ac_user
            if ac_pass:
                payload["password"] = ac_pass
            resp = requests.post(f"{API}/api/cameras", json=payload, timeout=10)
            if resp.status_code == 201:
                st.success(f"Camera {ac_id} added!")
                st.rerun()
            else:
                st.error(f"Failed: {resp.text}")

# ─── Register Person (3-View) ─────────────────────────────────────────────────
with tab_register:
    st.header("Register Person — 3-View Face Capture")
    st.markdown(
        "Upload **3 photos** (Front, Left profile, Right profile) for best recognition accuracy. "
        "Each photo must contain exactly one clearly visible face."
    )

    with st.form("register_3view"):
        col_info1, col_info2 = st.columns(2)
        with col_info1:
            rv_id = st.text_input("Person ID *", placeholder="BSF-001")
            rv_name = st.text_input("Full Name *", placeholder="Rajesh Kumar")
            rv_role = st.text_input("Role", placeholder="Border Officer")
        with col_info2:
            rv_badge = st.text_input("Badge ID", placeholder="B-1234")
            rv_bop = st.text_input("Assigned BOP", placeholder="BOP-01")
            rv_access = st.selectbox("Access Level", ["standard", "elevated", "restricted"])

        st.divider()
        st.subheader("Face Photos (3 Views)")

        col_front, col_left, col_right = st.columns(3)
        with col_front:
            st.markdown("**View 1 — Front**")
            photo_front = st.file_uploader(
                "Front-facing photo", type=["jpg", "jpeg", "png"], key="photo_front"
            )
            if photo_front:
                st.image(photo_front, caption="Front", use_container_width=True)

        with col_left:
            st.markdown("**View 2 — Left Profile**")
            photo_left = st.file_uploader(
                "Left profile photo", type=["jpg", "jpeg", "png"], key="photo_left"
            )
            if photo_left:
                st.image(photo_left, caption="Left", use_container_width=True)

        with col_right:
            st.markdown("**View 3 — Right Profile**")
            photo_right = st.file_uploader(
                "Right profile photo", type=["jpg", "jpeg", "png"], key="photo_right"
            )
            if photo_right:
                st.image(photo_right, caption="Right", use_container_width=True)

        reg3_submit = st.form_submit_button("Register with 3 Views", type="primary")

        if reg3_submit:
            if not rv_id or not rv_name:
                st.warning("Person ID and Full Name are required.")
            else:
                photos = [p for p in [photo_front, photo_left, photo_right] if p is not None]
                if len(photos) == 0:
                    st.warning("Upload at least one face photo.")
                else:
                    if len(photos) < 3:
                        st.info(f"Registering with {len(photos)}/3 views. More views = better accuracy.")

                    files = [("face_images", (p.name, p.read(), p.type)) for p in photos]
                    data = {
                        "person_id": rv_id,
                        "name": rv_name,
                        "role": rv_role or None,
                        "badge_id": rv_badge or None,
                        "assigned_bop": rv_bop or None,
                        "access_level": rv_access,
                    }
                    resp = requests.post(f"{API}/api/personnel/register", data=data, files=files, timeout=30)
                    if resp.status_code == 201:
                        result = resp.json()
                        st.success(
                            f"Successfully registered **{rv_name}** ({rv_id}) "
                            f"with **{result.get('face_count', len(photos))}** face embedding(s) in Qdrant!"
                        )
                        st.json(result)
                    elif resp.status_code == 409:
                        st.error(f"Person ID `{rv_id}` already exists. Use a different ID or delete first.")
                    elif resp.status_code == 422:
                        st.error(f"Face detection failed: {resp.json().get('detail', resp.text)}")
                    else:
                        st.error(f"Registration failed ({resp.status_code}): {resp.text}")

# ─── Personnel ────────────────────────────────────────────────────────────────
with tab_personnel:
    st.header("Registered Personnel")

    try:
        people = requests.get(f"{API}/api/personnel", timeout=5).json()
        if people:
            st.dataframe(people, use_container_width=True)
        else:
            st.info("No personnel registered yet")
    except Exception as e:
        st.error(str(e))

    st.subheader("Delete Person")
    del_id = st.text_input("Person ID to delete", key="del_person_id")
    if st.button("Delete Person") and del_id:
        resp = requests.delete(f"{API}/api/personnel/{del_id}", timeout=10)
        if resp.status_code == 200:
            st.success(f"Deleted {del_id}")
            st.rerun()
        else:
            st.error(f"Failed ({resp.status_code}): {resp.text}")

# ─── Events ──────────────────────────────────────────────────────────────────
with tab_events:
    st.header("Events")

    col_f1, col_f2, col_f3 = st.columns(3)
    with col_f1:
        ev_type = st.selectbox("Event Type", ["", "INTRUSION", "LOITERING", "WRONG_DIRECTION", "WATCHLIST_VEHICLE"])
    with col_f2:
        ev_severity = st.selectbox("Severity", ["", "LOW", "MEDIUM", "HIGH", "CRITICAL"])
    with col_f3:
        ev_status = st.selectbox("Status", ["", "ALERT", "ACKNOWLEDGED", "UNDER_INVESTIGATION", "RESOLVED"])

    params = {}
    if ev_type:
        params["event_type"] = ev_type
    if ev_severity:
        params["severity"] = ev_severity
    if ev_status:
        params["status"] = ev_status

    try:
        events = requests.get(f"{API}/api/events", params=params, timeout=5).json()
        if events:
            st.dataframe(events, use_container_width=True)
        else:
            st.info("No events found")
    except Exception as e:
        st.error(str(e))

# ─── Alerts ──────────────────────────────────────────────────────────────────
with tab_alerts:
    st.header("Alerts (MEDIUM / HIGH / CRITICAL)")

    try:
        alerts = requests.get(f"{API}/api/alerts", timeout=5).json()
        if alerts:
            for alert in alerts:
                severity_color = {"CRITICAL": "red", "HIGH": "orange", "MEDIUM": "blue"}.get(
                    alert["severity"], "gray"
                )
                st.markdown(
                    f"**:{severity_color}[{alert['severity']}]** | "
                    f"`{alert['event_id']}` | {alert['event_type']} | "
                    f"Camera: {alert['camera_id']} | Status: {alert['status']} | "
                    f"{alert['created_at']}"
                )
        else:
            st.info("No alerts")
    except Exception as e:
        st.error(str(e))
