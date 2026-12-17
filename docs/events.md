# Local analytics event schema

Events are written to the local SQLite `stored_events` table with `entity_type="analytics"`. The JSON payload has this stable envelope:

```json
{
  "event": "payment_collected",
  "properties": { "memberId": "m1" }
}
```

`event` is one of: `squad_created`, `intent_submitted`, `proposal_viewed`, `pool_joined`, `pool_locked`, `payment_collected`, `checkout_confirmed`, `order_delivered`, or `table_booked`. The SQL row also contains a numeric `id`, `entity_id`, and UTC `created_at` timestamp. Properties are event-specific and must not contain payment credentials or LLM secrets.

| Event | Entity ID | Properties |
| --- | --- | --- |
| `squad_created` | squad ID | `campusId`, `memberCount` |
| `intent_submitted` | member ID | `diet`, `maxPrice`, `mood` |
| `proposal_viewed` | squad ID | `memberCount`, `proposalCount` |
| `pool_joined` | pool ID | `restaurantId`, `gateId`, `squadId`, `orderCount` |
| `pool_locked` | pool ID | `reason`, `orderCount` |
| `payment_collected` | pool ID | `memberId` |
| `checkout_confirmed` | pool ID | `orderCount`, `restaurantId` |
| `order_delivered` | pool ID | `gate`, `riderName` |
| `table_booked` | booking ID | `restaurantId`, `partySize`, `perHeadBudget` |

The Ops dashboard aggregates event counts from this local table. Demo reset clears demo events.
