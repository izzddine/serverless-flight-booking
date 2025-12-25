# Hold Seat Lambda

## Purpose
Temporarily reserves a seat for a flight while the user completes booking.

## Input
POST /reservations/hold

```json
{
  "flightId": "FLIGHT#RJ101#2025-12-30T08:00Z",
  "passengerName": "Izzeddine",
  "passengerEmail": "izz@example.com"
}
