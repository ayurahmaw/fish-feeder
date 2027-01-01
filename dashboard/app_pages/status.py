"""Status / overview page: is the feeder healthy and what happens next?"""

from __future__ import annotations

from datetime import timedelta

import pandas as pd
import streamlit as st

import data
import ui
from actions import client_command, confirm_feed, notify_command, notify_failure
from i18n import alert_label, state_label, status_label, t

device = st.session_state["device"]


@st.fragment(run_every="2s")
def render() -> None:
    status = data.status_of(device["id"])
    if not status or status.get("measured_at") is None:
        st.info(t("no_telemetry"))
        return

    level = status["feed_level_pct"]
    threshold = status["low_feed_threshold_pct"] or 0
    online = bool(status["is_online"])
    schedules = data.schedules(device["id"])
    active = [item for item in schedules if item["is_active"]]
    upcoming = ui.next_run(active)

    if status["is_empty"]:
        st.error(t("welcome_empty"), icon=":material/error:")
    elif status["is_low"]:
        st.warning(t("welcome_low"), icon=":material/warning:")

    ph = status.get("ph")
    tds_ppm = status.get("tds_ppm")
    water_temp_c = status.get("water_temp_c")
    ph_min = status.get("ph_min") or 0
    ph_max = status.get("ph_max") or 14
    tds_max = status.get("tds_max_ppm") or 0

    if status.get("is_ph_low"):
        st.warning(
            t("ph_low_banner", value=ui.fmt_ph(ph), min=ui.fmt_ph(ph_min)),
            icon=":material/science:",
        )
    elif status.get("is_ph_high"):
        st.warning(
            t("ph_high_banner", value=ui.fmt_ph(ph), max=ui.fmt_ph(ph_max)),
            icon=":material/science:",
        )
    if status.get("is_tds_high"):
        st.warning(
            t("tds_banner", value=ui.fmt_tds(tds_ppm), max=ui.fmt_tds(tds_max)),
            icon=":material/water:",
        )

    rows = data.telemetry(
        device["id"], data.sql_stamp(data.sql_now() - timedelta(days=7))
    )
    frame = (
        pd.DataFrame(rows)
        if rows
        else pd.DataFrame(columns=["recorded_at", "feed_level_pct"])
    )
    if not frame.empty:
        frame["recorded_at"] = pd.to_datetime(frame["recorded_at"])
        frame["feed_level_pct"] = pd.to_numeric(
            frame["feed_level_pct"], errors="coerce"
        )

    left, right = st.columns([1.1, 1.4], gap="medium")

    with left:
        with st.container(border=True, key="card_hero"):
            st.subheader(t("hopper_level"))
            if status["is_empty"]:
                ui.badge(t("badge_empty"), "critical")
            elif status["is_low"]:
                ui.badge(t("badge_low"), "warning")
            else:
                ui.badge(t("badge_healthy"), "healthy")
            estimate = ui.days_left(frame, level)
            caption = (
                t("days_left", days=max(1, round(estimate)))
                if estimate is not None
                else t("days_left_unknown")
            )
            ui.feed_hero(level, threshold, t("alert_threshold"), caption)

    with right:
        first, second, third = st.columns(3)
        with first:
            ui.metric_card(
                "settings_input_component",
                t("device_state"),
                state_label(status["state"]),
                t("stepper_ready"),
            )
        with second:
            ui.metric_card(
                "wifi",
                t("connection"),
                "Online" if online else "Offline",
                t("signal_stable"),
            )
        with third:
            ui.metric_card(
                "schedule",
                t("last_seen"),
                ui.fmt_datetime(status["measured_at"]),
                t("latest_telemetry"),
                key="metric_last_seen",
            )

    with st.container(border=True, key="card_water"):
        st.caption(t("water_quality"))
        ph_col, tds_col, temp_col = st.columns(3)
        with ph_col:
            st.metric(t("ph"), ui.fmt_ph(ph), icon=":material/science:")
            if ph is None:
                st.caption(t("sensor_no_data"))
            else:
                st.caption(
                    t("ph_range", min=ui.fmt_ph(ph_min), max=ui.fmt_ph(ph_max))
                )
            if status.get("is_ph_low"):
                ui.badge(alert_label("ph_low"), "warning")
            elif status.get("is_ph_high"):
                ui.badge(alert_label("ph_high"), "warning")
            else:
                ui.badge(t("ph_normal"), "healthy")
        with tds_col:
            st.metric(
                t("tds"),
                f"{ui.fmt_tds(tds_ppm)} ppm" if tds_ppm is not None else "—",
                icon=":material/water:",
            )
            if tds_ppm is None:
                st.caption(t("sensor_no_data"))
            else:
                st.caption(t("tds_max", max=ui.fmt_tds(tds_max)))
            if status.get("is_tds_high"):
                ui.badge(alert_label("tds_high"), "warning")
            else:
                ui.badge(t("tds_normal"), "healthy")
        with temp_col:
            st.metric(
                t("water_temp"),
                f"{ui.num(water_temp_c, 2)} °C" if water_temp_c is not None else "—",
                icon=":material/thermostat:",
            )
            st.caption(
                t("water_temp_source")
                if water_temp_c is not None
                else t("sensor_no_data")
            )

    schedule_col, activity_col = st.columns(2)
    with schedule_col:
        with st.container(border=True):
            st.caption(t("today"))
            st.subheader(t("next_schedule"))
            if upcoming:
                when, seconds = upcoming
                st.markdown(f"### :material/schedule: {when:%H:%M}")
                st.caption(t("in_duration", duration=ui.duration_text(seconds)))
                for item in active:
                    st.markdown(
                        f":material/circle: {item['feed_time'][:5]} · "
                        f"**{item['name']}**"
                    )
            else:
                st.caption(t("no_active_schedule"))
            st.page_link(
                "app_pages/schedules.py",
                label=t("manage"),
                icon=":material/chevron_right:",
            )

    with activity_col:
        with st.container(border=True):
            st.caption(t("latest_activity"))
            st.subheader(t("feeding_event"))
            latest = data.latest_feeding_log(device["id"])
            if latest:
                ui.badge(
                    status_label(latest["status"]),
                    "success" if latest["status"] == "success" else "critical",
                )
                name = latest["schedule_name"] or t("manual")
                st.markdown(f"### :material/check_circle: {name}")
                st.caption(
                    f"{ui.fmt_when(latest['requested_at'])} · "
                    f"{latest['portions']} {t('portions')}"
                )
            else:
                st.caption(t("no_feeding_yet"))


render()

# Quick actions live outside the auto-refreshing fragment so the confirmation
# dialog is never re-entered by the 2-second tick.
status = data.status_of(device["id"])
online = bool(status and status["is_online"])

with st.container(border=True, key="card_quick"):
    text_col, action_col = st.columns([3, 2], vertical_alignment="center")
    with text_col:
        st.markdown(f"**{t('quick_actions')}**")
        st.caption(t("quick_actions_sub"))
    with action_col:
        with st.container(horizontal=True, horizontal_alignment="right"):
            if st.button(
                t("feed_now"),
                icon=":material/bolt:",
                type="primary",
                disabled=not online,
                key="quick_feed",
            ):
                confirm_feed(int(st.session_state.get("manual_portions", 2)))
            if st.button(
                t("request_state"),
                icon=":material/restart_alt:",
                disabled=not online,
                key="quick_state",
            ):
                try:
                    result = client_command(device, "get_state")
                except Exception as exc:
                    notify_failure(exc)
                else:
                    notify_command(result, "state_requested")
                st.rerun()
