import json
from datetime import datetime, timezone
from pathlib import Path


# Ticket statuses that indicate unfinished work.
ACTIVE_STATUSES = {
    "assigned",
    "in-process",
    "in progress",
    "in_progress",
}

# Keep the monitoring log beside this Python file.
LOG_FILE = Path(__file__).resolve().parent / "runtime_monitor.jsonl"


def check_before_removal(cursor, employee_id):
    """Check whether the employee has unfinished assigned tickets."""

    cursor.execute(
        """
        SELECT ticket_id, title, ticket_status
        FROM trouble_tickets
        WHERE assigned_admin = %s
        """,
        (employee_id,),
    )

    rows = cursor.fetchall()

    active_tickets = []

    for row in rows:
        ticket = row_to_dict(cursor, row)

        status = str(ticket["ticket_status"]).strip().lower()

        if status in ACTIVE_STATUSES:
            active_tickets.append(ticket)

    return active_tickets


def row_to_dict(cursor, row):
    """Convert a database row into a dictionary."""
    if row is None:
        return None

    if isinstance(row, dict):
        return row

    columns = [column[0] for column in cursor.description]
    return dict(zip(columns, row))


def capture_tickets_before_removal(cursor, employee_id):
    """Record tickets assigned to the employee before deletion."""
    cursor.execute(
        """
        SELECT ticket_id, title, ticket_status
        FROM trouble_tickets
        WHERE assigned_admin = %s
        """,
        (employee_id,),
    )

    rows = cursor.fetchall()

    return [
        row_to_dict(cursor, row)
        for row in rows
    ]


def check_tickets_after_removal(
    cursor, employee_id, tickets_before
):
    """Detect unfinished tickets that became unassigned."""
    tickets_after = []
    violations = []

    for ticket in tickets_before:
        cursor.execute(
            """
            SELECT ticket_id, title, ticket_status, assigned_admin
            FROM trouble_tickets
            WHERE ticket_id = %s
            """,
            (ticket["ticket_id"],),
        )

        row = cursor.fetchone()
        result = row_to_dict(cursor, row)

        if result is None:
            continue

        tickets_after.append(result)

        status = str(result["ticket_status"]).strip().lower()

        if (
            result["assigned_admin"] is None
            and status in ACTIVE_STATUSES
        ):
            violations.append(result)

    event = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": "employee_removal",
        "employee_id": employee_id,
        "tickets_before": tickets_before,
        "tickets_after": tickets_after,
        "violation_detected": bool(violations),
        "violations": violations,
    }

    with LOG_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(event, default=str) + "\n")

    return violations

def record_event(
    cursor,
    actor_id,
    event_type,
    target_id=None,
    outcome="SUCCESS",
    metadata=None
):
    """Store an event in the runtime_events table."""

    cursor.execute(
        """
        INSERT INTO runtime_events
        (actor_id, event_type, target_id, event_time, outcome, metadata)
        VALUES (%s, %s, %s, UTC_TIMESTAMP(6), %s, %s)
        """,
        (
            actor_id,
            event_type,
            target_id,
            outcome,
            json.dumps(metadata) if metadata else None
        )
    )


ALERT_THRESHOLD = 10
ALERT_WINDOW_MINUTES = 5

SUPER_ADMIN_EVENTS = (
    'ADD_EMPLOYEE',
    'REMOVE_EMPLOYEE',
    'UPDATE_SALARY'
)


def get_recent_event_count(
    cursor,
    actor_id,
    event_types,
    window_minutes
):
    """Count successful events for an actor within a time window."""

    if not event_types:
        raise ValueError("At least one event type must be provided.")

    placeholders = ", ".join(["%s"] * len(event_types))

    query = f"""
        SELECT COUNT(*) AS event_count
        FROM runtime_events
        WHERE actor_id = %s
          AND event_type IN ({placeholders})
          AND outcome = 'SUCCESS'
          AND event_time >=
              DATE_SUB(UTC_TIMESTAMP(6), INTERVAL %s MINUTE)
          AND event_time <= UTC_TIMESTAMP(6)
    """

    params = (actor_id, *event_types, window_minutes)

    cursor.execute(query, params)

    result = cursor.fetchone()

    return result["event_count"]


def update_policy_alert(
    cursor,
    actor_id,
    event_types,
    alert_type,
    threshold,
    window_minutes
):
    """Create, maintain, or resolve an alert for a monitoring policy."""

    event_count = get_recent_event_count(
        cursor,
        actor_id,
        event_types,
        window_minutes
    )

    # Check whether an active alert already exists.
    cursor.execute(
        """
        SELECT alert_id
        FROM runtime_alerts
        WHERE actor_id = %s
          AND alert_type = %s
          AND status = 'ACTIVE'
        ORDER BY alert_id DESC
        LIMIT 1
        """,

        (actor_id, alert_type)
    )

    active_alert = cursor.fetchone()

    if event_count >= threshold:

        if active_alert is None:
            # Create a new alert.
            cursor.execute(
                """
                INSERT INTO runtime_alerts
                (actor_id, alert_type, event_count, alert_time, status)
                VALUES (%s, %s, %s, UTC_TIMESTAMP(6), 'ACTIVE')
                """,
                (actor_id, alert_type, event_count)
            )

            return {
                "alert_created": True,
                "event_count": event_count
            }

        else:
            # Update the count without creating a duplicate alert.
            cursor.execute(
                """
                UPDATE runtime_alerts
                SET event_count = %s
                WHERE alert_id = %s
                """,
                (event_count, active_alert["alert_id"])
            )

    else:

        if active_alert is not None:
            # Resolve the alert when the count falls below threshold.
            cursor.execute(
                """
                UPDATE runtime_alerts
                SET status = 'RESOLVED',
                    resolved_time = UTC_TIMESTAMP(6)
                WHERE alert_id = %s
                """,
                (active_alert["alert_id"],)
            )

    return {
        "alert_created": False,
        "event_count": event_count
    }


def update_activity_alert(cursor, actor_id):
    """
    Preserve the existing Super Admin monitoring interface.
    """

    return update_policy_alert(
        cursor=cursor,
        actor_id=actor_id,
        event_types=SUPER_ADMIN_EVENTS,
        alert_type='SENSITIVE_ACTIVITY',
        threshold=ALERT_THRESHOLD,
        window_minutes=ALERT_WINDOW_MINUTES
    )
