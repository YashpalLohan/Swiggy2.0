# Impact model

All simulator inputs are labelled assumptions. Replace the bundled defaults with campus survey and finance data before using the outputs for planning.

- Incremental food orders = `max(0, active students × squad share × (squad orders/student − solo orders/student)) × pilot campuses`.
- Incremental GMV = incremental food orders × AOV + estimated Dineout bookings × 4 guests × AOV. Four guests is an explicit model assumption.
- Average delivery cost = modeled rider cost divided by modeled delivered orders. The output compares it with the configured rider cost for one solo drop.
- Fee saved/student = squad share × squad order frequency × pool rate × (solo fee − pooled fee ÷ orders/drop ÷ 4 students). Four students per squad is an explicit model assumption.
- Contribution margin delta = incremental GMV × take rate + solo baseline rider cost − modeled rider cost − pilot costs.
- Payback months = total pilot cost ÷ positive contribution before pilot costs. If contribution is not positive, the page reports no payback.

The model is illustrative and omits taxes, discounts, restaurant commissions, acquisition costs, and campus-specific seasonality.
