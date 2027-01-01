"""Control page: deliberate, auditable device commands."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import streamlit as st

import data
import db
import ui
from actions import client_command, confirm_feed, notify_command, notify_failure
from i18n import state_label, status_label, t

device = st.session_state["device"]
status = data.status_of(device["id"]) or {}
online = bool(status.get("is_online"))

st.warning(
    f"**{t('security_title')}** — {t('security_body')}", icon=":material/shield:"
)

row_one = st.columns(2)

with row_one[0]:
    with st.container(border=True, key="control_feed"):
        st.markdown("### :material/bolt:")
        st.subheader(t("manual_feeding"))
        st.caption(t("manual_feeding_sub"))
        if "manual_portions" not in st.session_state:
            st.session_state["manual_portions"] = 2
        portions = st.number_input(
            t("num_portions"), min_value=1, max_value=10, step=1,
            key="manual_portions",
        )
        if st.button(
            t("feed_now"),
            type="primary",
            icon=":material/bolt:",
            disabled=not online,
            key="control_feed_btn",
        ):
            confirm_feed(int(portions))

with row_one[1]:
    with st.container(border=True):
        st.markdown("### :material/restart_alt:")
        st.subheader(t("device_state"))
        st.caption(t("device_state_sub"))
        first, second, third = st.columns(3)
        first.caption(t("state_tile"))
        first.markdown(f"**{state_label(status.get('state'))}**")
        second.caption(t("sensor_distance"))
        second.markdown(f"**{ui.num(status.get('distance_cm'))} cm**")
        third.caption(t("last_seen"))
        third.markdown(f"**{ui.fmt_datetime(status.get('measured_at'))}**")
        if st.button(
            t("request_fresh"),
            icon=":material/refresh:",
            disabled=not online,
            key="control_state",
        ):
            try:
                result = client_command(device, "get_state")
            except Exception as exc:
                notify_failure(exc)
            else:
                notify_command(result, "state_requested")
            st.rerun()

row_two = st.columns(2)

with row_two[0]:
    with st.container(border=True):
        st.markdown("### :material/tune:")
        st.subheader(t("feed_threshold"))
        st.caption(t("feed_threshold_sub"))
        if "threshold" not in st.session_state:
            st.session_state["threshold"] = int(
                device["low_feed_threshold_pct"] or 20
            )
        threshold = st.slider(
            t("feed_threshold"),
            5,
            50,
            step=5,
            key="threshold",
            label_visibility="collapsed",
        )
        value_col, badge_col = st.columns([1, 2], vertical_alignment="center")
        value_col.markdown(f"### {threshold}%")
        with badge_col:
            ui.badge(t("low_feed_alert"), "warning")
        if st.button(
            t("apply_threshold"),
            icon=":material/send:",
            disabled=not online,
            key="apply_threshold",
        ):
            db.set_low_feed_threshold(device["id"], int(threshold))
            try:
                result = client_command(
                    device, "set_threshold", {"threshold_pct": int(threshold)}
                )
            except Exception as exc:
                notify_failure(exc)
            else:
                notify_command(result, "threshold_sent", pct=int(threshold))
            st.rerun()

with row_two[1]:
    with st.container(border=True):
        st.markdown("### :material/schedule:")
        st.subheader(t("device_clock"))
        st.caption(t("device_clock_sub"))

        saved_tz = (device.get("timezone") or "Asia/Jakarta").strip() or "Asia/Jakarta"
        tz_name = st.text_input(
            t("timezone"),
            value=saved_tz,
            key=f"device_timezone_{device['id']}",
            help=t("timezone_hint"),
        ).strip()

        try:
            zone = ZoneInfo(tz_name)
        except Exception:
            zone = None

        if zone is None:
            st.error(t("timezone_invalid", tz=tz_name or "-"))
        else:
            local_now = datetime.now(timezone.utc).astimezone(zone)
            st.caption(
                t("device_time_preview", time=local_now.strftime("%Y-%m-%d %H:%M:%S"))
            )

        save_col, sync_col = st.columns(2)
        if save_col.button(
            t("save_timezone"),
            icon=":material/save:",
            disabled=zone is None,
            key=f"save_timezone_{device['id']}",
        ):
            db.set_device_timezone(device["id"], tz_name)
            data.clear_reads()
            ui.toast_after_rerun(t("timezone_saved", tz=tz_name))
            st.rerun()

        if sync_col.button(
            t("sync_rtc"),
            icon=":material/schedule:",
            disabled=not online or zone is None,
            key=f"sync_rtc_{device['id']}",
        ):
            db.set_device_timezone(device["id"], tz_name)
            payload = {"datetime": local_now.strftime("%Y-%m-%dT%H:%M:%S")}
            try:
                result = client_command(device, "set_rtc", payload)
            except Exception as exc:
                notify_failure(exc)
            else:
                notify_command(result, "rtc_sent")
            st.rerun()

with st.container(border=True):
    st.markdown("### :material/water:")
    st.subheader(t("water_thresholds"))
    st.caption(t("water_thresholds_sub"))
    ph_min_col, ph_max_col, tds_col = st.columns(3)
    with ph_min_col:
        water_ph_min = st.number_input(
            t("ph_min"),
            min_value=0.0,
            max_value=14.0,
            value=float(status.get("ph_min") or 6.5),
            step=0.1,
            format="%.1f",
            key=f"water_ph_min_{device['id']}",
        )
    with ph_max_col:
        water_ph_max = st.number_input(
            t("ph_max"),
            min_value=0.0,
            max_value=14.0,
            value=float(status.get("ph_max") or 8.0),
            step=0.1,
            format="%.1f",
            key=f"water_ph_max_{device['id']}",
        )
    with tds_col:
        water_tds_max = st.number_input(
            t("tds_max_label"),
            min_value=0.0,
            max_value=1000.0,
            value=float(status.get("tds_max_ppm") or 500.0),
            step=10.0,
            format="%.0f",
            key=f"water_tds_max_{device['id']}",
        )
    if water_ph_min >= water_ph_max:
        st.error(t("ph_range_invalid"))
    elif st.button(
        t("save_thresholds"),
        icon=":material/save:",
        key="save_water_thresholds",
    ):
        db.set_water_thresholds(
            device["id"],
            ph_min=float(water_ph_min),
            ph_max=float(water_ph_max),
            tds_max_ppm=float(water_tds_max),
        )
        data.clear_reads()
        ui.toast_after_rerun(t("water_thresholds_saved"))
        st.rerun()

with st.container(border=True):
    st.markdown("### :material/precision_manufacturing:")
    st.subheader(t("stepper_test"))
    st.caption(t("stepper_test_sub"))
    close_col, open_col = st.columns(2)

    if close_col.button(
        t("stepper_close"),
        icon=":material/lock:",
        disabled=not online,
        key="stepper_test_0",
    ):
        try:
            result = client_command(device, "stepper_test", {"angle": 0})
        except Exception as exc:
            notify_failure(exc)
        else:
            notify_command(result, "stepper_test_sent", deg=0)
        st.rerun()

    if open_col.button(
        t("stepper_open"),
        icon=":material/lock_open:",
        disabled=not online,
        key="stepper_test_45",
    ):
        try:
            result = client_command(device, "stepper_test", {"angle": 45})
        except Exception as exc:
            notify_failure(exc)
        else:
            notify_command(result, "stepper_test_sent", deg=45)
        st.rerun()

with st.container(border=True):
    head_left, head_right = st.columns([3, 1], vertical_alignment="center")
    head_left.subheader(t("command_activity"))
    head_left.caption(t("command_activity_sub"))
    with head_right:
        with st.container(horizontal=True, horizontal_alignment="right"):
            ui.badge(t("ack_timeout_badge"), "neutral")

    commands = data.recent_commands(device["id"])
    if not commands:
        ui.empty_state("receipt_long", t("no_commands"), t("no_commands"))
    else:
        for command in commands:
            icon_col, body_col, time_col, badge_col = st.columns(
                [0.4, 5, 2, 1.3], vertical_alignment="center"
            )
            icon_col.markdown(":material/terminal:")
            with body_col:
                st.markdown(f"**{command['type']}**")
                payload = str(command["payload"] or "")
                if len(payload) > 64:
                    payload = payload[:61] + "…"
                st.caption(f"{command['command_id'][:20]} · {payload}")
            time_col.caption(ui.fmt_when(command["created_at"]))
            with badge_col:
                ui.badge(
                    status_label(command["status"]),
                    ui.STATUS_TONE.get(command["status"], "neutral"),
                )
