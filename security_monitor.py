
import streamlit as st
from database import get_connection


def show_security_monitor_dashboard():

    # Verify role before displaying anything
    user = st.session_state.get('user')

    if (
        not st.session_state.get('logged_in', False)
        or not user
        or user.get('role') != 'security_monitor'
    ):
        st.error("Unauthorized access.")
        st.session_state['logged_in'] = False
        st.session_state.pop('user', None)
        st.rerun()
        return

    # Dashboard header
    st.title("Security Monitoring Dashboard")
    st.caption(
        "Independent monitoring of Super Admin, "
        "Administrator and Customer Support activities."
    )

    st.divider()

    # Fetch monitoring statistics
    conn = get_connection()

    if conn is None:
        st.error("Unable to connect to the monitoring database.")
        return

    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT COUNT(*) AS total
        FROM runtime_events
        """)
        total_events = cursor.fetchone()['total']

        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM runtime_alerts
            WHERE status = 'ACTIVE'
        """)
        active_alerts = cursor.fetchone()['total']

        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM runtime_alerts
            WHERE status = 'RESOLVED'
        """)
        resolved_alerts = cursor.fetchone()['total']

    finally:
        cursor.close()
        conn.close()

    # Display summary metrics
    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Total Events", total_events)
    col2.metric("Active Alerts", active_alerts)
    col3.metric("Resolved Alerts", resolved_alerts)
    col4.metric("Monitored Roles", 3)

    st.divider()

    # Dashboard sections
    st.subheader("Active Alerts")

    conn = get_connection()

    if conn:
        cursor = conn.cursor(dictionary=True)

        try:
            cursor.execute("""
                SELECT
                    a.alert_id,
                    a.actor_id,
                    u.first_name,
                    u.last_name,
                    u.role,
                    a.alert_type,
                    a.event_count,
                    a.alert_time,
                    a.status
                FROM runtime_alerts a
                LEFT JOIN users u
                    ON a.actor_id = u.user_id
                WHERE a.status = 'ACTIVE'
                ORDER BY a.alert_time DESC
            """)

            active_alerts = cursor.fetchall()

            if active_alerts:
                st.dataframe(
                    active_alerts,
                    use_container_width=True,
                    hide_index=True
                )
            else:
                st.success("No active security alerts.")

        except Exception as e:
            st.error(f"Unable to fetch active alerts: {e}")

        finally:
            cursor.close()
            conn.close()

    else:
        st.error("Database connection failed.")



    st.subheader("Recent Runtime Events")

    # Filter options
    col1, col2, col3 = st.columns(3)

    with col1:
        selected_role = st.selectbox(
            "Filter by Role",
            [
                "All Roles",
                "Super Admin",
                "Administrator",
                "Customer Support"
            ]
        )

    with col2:
        selected_event = st.selectbox(
            "Filter by Event Type",
            [
                "All Events",
                "ADD_EMPLOYEE",
                "REMOVE_EMPLOYEE",
                "UPDATE_SALARY",
                "ADD_BOOK",
                "UPDATE_STOCK",
                "REMOVE_BOOK",
                "CANCEL_ORDER"
            ]
        )

    with col3:
        selected_outcome = st.selectbox(
            "Filter by Outcome",
            [
                "All Outcomes",
                "SUCCESS",
                "BLOCKED",
                "FAILED"
            ]
        )

    # Build query conditions
    conditions = [
        """
        u.role IN (
            'super_admin',
            'administrator',
            'customer_support'
        )
        """
    ]

    params = []

    # Role filter
    role_mapping = {
        "Super Admin": "super_admin",
        "Administrator": "administrator",
        "Customer Support": "customer_support"
    }

    if selected_role != "All Roles":
        conditions.append("u.role = %s")
        params.append(role_mapping[selected_role])

    # Event type filter
    if selected_event != "All Events":
        conditions.append("e.event_type = %s")
        params.append(selected_event)

    # Outcome filter
    if selected_outcome != "All Outcomes":
        conditions.append("e.outcome = %s")
        params.append(selected_outcome)

    where_clause = " AND ".join(conditions)

    conn = get_connection()

    if conn:
        cursor = conn.cursor(dictionary=True)

        try:
            query = f"""
                SELECT
                    e.event_id,
                    e.actor_id,
                    u.first_name,
                    u.last_name,
                    u.role,
                    e.event_type,
                    e.target_id,
                    e.event_time,
                    e.outcome,
                    e.metadata
                FROM runtime_events e
                LEFT JOIN users u
                    ON e.actor_id = u.user_id
                WHERE {where_clause}
                ORDER BY e.event_time DESC
                LIMIT 100
            """

            cursor.execute(query, tuple(params))
            recent_events = cursor.fetchall()

            if recent_events:
                st.dataframe(
                    recent_events,
                    use_container_width=True,
                    hide_index=True
                )
            else:
                st.info("No events match the selected filters.")

        except Exception as e:
            st.error(f"Unable to fetch runtime events: {e}")

        finally:
            cursor.close()
            conn.close()

    else:
        st.error("Database connection failed.")


    st.subheader("Alert History")

    conn = get_connection()

    if conn:
        cursor = conn.cursor(dictionary=True)

        try:
            cursor.execute("""
                SELECT
                    a.alert_id,
                    a.actor_id,
                    u.first_name,
                    u.last_name,
                    u.role,
                    a.alert_type,
                    a.event_count,
                    a.alert_time,
                    a.status,
                    a.resolved_time
                FROM runtime_alerts a
                LEFT JOIN users u
                    ON a.actor_id = u.user_id
                ORDER BY a.alert_time DESC
            """)

            alert_history = cursor.fetchall()

            if alert_history:
                st.dataframe(
                    alert_history,
                    use_container_width=True,
                    hide_index=True
                )
            else:
                st.info("No alert history available.")

        except Exception as e:
            st.error(f"Unable to fetch alert history: {e}")

        finally:
            cursor.close()
            conn.close()

    else:
        st.error("Database connection failed.")
