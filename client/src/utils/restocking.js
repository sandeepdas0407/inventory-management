// Restocking recommendation logic. All amounts are in USD; convert only for display.

// Lower rank = higher priority. Unknown trends sort last.
const TREND_RANK = { increasing: 0, stable: 1, decreasing: 2 }

const lineCost = (quantity, unitCost) => Math.round(quantity * unitCost * 100) / 100

// Rank forecasts by trend, then by demand gap (largest growth first).
export function rankForecasts(forecasts) {
  return [...forecasts].sort((a, b) => {
    const trendDiff = (TREND_RANK[a.trend] ?? 3) - (TREND_RANK[b.trend] ?? 3)
    if (trendDiff !== 0) return trendDiff
    return (b.forecasted_demand - b.current_demand) - (a.forecasted_demand - a.current_demand)
  })
}

// Cost of buying the full forecasted demand for every item.
export function fullForecastCost(forecasts) {
  return forecasts.reduce((sum, f) => sum + lineCost(f.forecasted_demand, f.unit_cost), 0)
}

/**
 * Greedy budget fill: walk items in priority order, buying each item's full
 * forecasted demand while it fits. The first item that doesn't fit gets the
 * largest whole quantity the remaining budget allows, and allocation stops
 * there, so lower-priority items never jump ahead of a partially funded one.
 *
 * Excluded SKUs are skipped before allocation, which lets their share of the
 * budget flow to the next items instead of being left unspent.
 *
 * Returns every ranked item (excluded ones included, so the UI can re-enable
 * them) with quantity 0 for anything unfunded.
 */
export function recommendRestock(forecasts, budget, excludedSkus = new Set()) {
  let remaining = budget
  let stopped = false
  let totalCost = 0

  const rows = rankForecasts(forecasts).map(f => {
    const excluded = excludedSkus.has(f.item_sku)
    let quantity = 0

    if (!excluded && !stopped) {
      const fullCost = lineCost(f.forecasted_demand, f.unit_cost)
      if (fullCost <= remaining) {
        quantity = f.forecasted_demand
      } else {
        // Divide in integer cents: float division like 74.97 / 24.99 can land a
        // hair under the true integer and floor away a unit that actually fits.
        quantity = Math.floor(Math.round(remaining * 100) / Math.round(f.unit_cost * 100))
        stopped = true
      }
    }

    const cost = lineCost(quantity, f.unit_cost)
    remaining = Math.round((remaining - cost) * 100) / 100
    totalCost += cost

    return {
      sku: f.item_sku,
      name: f.item_name,
      trend: f.trend,
      unit_cost: f.unit_cost,
      lead_time_days: f.lead_time_days,
      forecasted_demand: f.forecasted_demand,
      quantity,
      line_total: cost,
      partial: quantity > 0 && quantity < f.forecasted_demand,
      excluded
    }
  })

  return {
    rows,
    selected: rows.filter(r => r.quantity > 0),
    totalCost: Math.round(totalCost * 100) / 100,
    remaining: Math.round((budget - totalCost) * 100) / 100
  }
}
