<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="card budget-card">
        <label class="budget-label" for="budget-slider">{{ t('restocking.budget') }}</label>
        <input
          id="budget-slider"
          v-model.number="budget"
          class="budget-slider"
          type="range"
          min="0"
          :max="maxBudget"
          step="1000"
        />
        <span class="budget-value">{{ money(budget) }}</span>
      </div>

      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.budget') }}</div>
          <div class="stat-value">{{ money(budget) }}</div>
        </div>
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.recommendedTotal') }}</div>
          <div class="stat-value">{{ money(recommendation.totalCost) }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.remaining') }}</div>
          <div class="stat-value">{{ money(recommendation.remaining) }}</div>
        </div>
        <div class="stat-card warning">
          <div class="stat-label">{{ t('restocking.itemsSelected') }}</div>
          <div class="stat-value">{{ recommendation.selected.length }}</div>
        </div>
      </div>

      <div v-if="placedOrder" class="card confirmation">
        <h3 class="card-title">{{ t('restocking.orderPlaced') }}</h3>
        <div class="confirmation-details">
          <div>{{ t('restocking.orderNumber') }}: <strong>{{ placedOrder.order_number }}</strong></div>
          <div>{{ t('restocking.total') }}: <strong>{{ money(placedOrder.total_cost) }}</strong></div>
          <div>{{ t('restocking.expectedDelivery') }}: <strong>{{ formatDate(placedOrder.expected_delivery) }}</strong></div>
        </div>
        <router-link to="/orders">{{ t('restocking.viewOrders') }}</router-link>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommendations') }}</h3>
          <button
            class="place-order-btn"
            type="button"
            :disabled="recommendation.selected.length === 0 || submitting || !!placedOrder"
            @click="placeOrder"
          >
            {{ submitting ? t('restocking.placing') : t('restocking.placeOrder') }}
          </button>
        </div>
        <div v-if="submitError" class="error submit-error">{{ submitError }}</div>
        <div v-if="recommendation.rows.length === 0" class="empty-note">{{ t('restocking.noForecasts') }}</div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>{{ t('restocking.table.include') }}</th>
                <th>{{ t('restocking.table.sku') }}</th>
                <th>{{ t('restocking.table.itemName') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th>{{ t('restocking.table.quantity') }}</th>
                <th>{{ t('restocking.table.unitCost') }}</th>
                <th>{{ t('restocking.table.lineTotal') }}</th>
                <th>{{ t('restocking.table.leadTime') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in recommendation.rows"
                :key="row.sku"
                :class="{ dimmed: row.excluded || row.quantity === 0 }"
              >
                <td>
                  <input
                    type="checkbox"
                    :checked="!row.excluded"
                    :aria-label="row.sku"
                    @change="toggleExcluded(row.sku)"
                  />
                </td>
                <td><strong>{{ row.sku }}</strong></td>
                <td>{{ translateProductName(row.name) }}</td>
                <td>
                  <span :class="['badge', trendClass(row.trend)]">{{ t(`trends.${row.trend}`) }}</span>
                </td>
                <td>
                  {{ row.quantity }}
                  <span v-if="row.partial" class="badge warning partial-badge">{{ t('restocking.partial') }}</span>
                  <span v-else-if="row.quantity === 0 && !row.excluded" class="not-funded">{{ t('restocking.notFunded') }}</span>
                </td>
                <td>{{ money(row.unit_cost, 2) }}</td>
                <td><strong>{{ money(row.line_total, 2) }}</strong></td>
                <td>{{ t('restocking.days', { count: row.lead_time_days }) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted, watch } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrencyWithDecimals } from '../utils/currency'
import { recommendRestock, fullForecastCost } from '../utils/restocking'

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency, currentLocale, translateProductName } = useI18n()

    const loading = ref(true)
    const error = ref(null)
    const forecasts = ref([])

    // Budget is always held in USD; only display is converted.
    const budget = ref(0)
    const maxBudget = ref(0)
    // Replaced (never mutated) on toggle so computed values pick up the change.
    const excludedSkus = ref(new Set())

    const submitting = ref(false)
    const submitError = ref(null)
    const placedOrder = ref(null)

    const recommendation = computed(() =>
      recommendRestock(forecasts.value, budget.value, excludedSkus.value)
    )

    const money = (amount, decimals = 0) =>
      formatCurrencyWithDecimals(amount, currentCurrency.value, decimals)

    const trendClass = (trend) => {
      const map = { increasing: 'success', stable: 'info', decreasing: 'warning' }
      return map[trend] || 'info'
    }

    const formatDate = (dateString) => {
      const date = new Date(dateString)
      if (isNaN(date.getTime())) return dateString
      const locale = currentLocale.value === 'ja' ? 'ja-JP' : 'en-US'
      // Date-only strings (YYYY-MM-DD) parse as UTC midnight; formatting them in
      // UTC keeps the calendar day from shifting back in timezones behind UTC.
      return date.toLocaleDateString(locale, { year: 'numeric', month: 'short', day: 'numeric', timeZone: 'UTC' })
    }

    const toggleExcluded = (sku) => {
      const next = new Set(excludedSkus.value)
      if (next.has(sku)) next.delete(sku)
      else next.add(sku)
      excludedSkus.value = next
    }

    const loadForecasts = async () => {
      try {
        loading.value = true
        error.value = null
        forecasts.value = await api.getDemandForecasts()

        // Slider max: full forecast cost rounded up to the next 10,000;
        // start at half of that, rounded to the 1,000 step.
        maxBudget.value = Math.ceil(fullForecastCost(forecasts.value) / 10000) * 10000
        budget.value = Math.round(maxBudget.value / 2 / 1000) * 1000
      } catch (err) {
        error.value = t('restocking.failedToLoad') + err.message
      } finally {
        loading.value = false
      }
    }

    const placeOrder = async () => {
      if (submitting.value || recommendation.value.selected.length === 0) return
      submitting.value = true
      submitError.value = null
      try {
        placedOrder.value = await api.createRestockingOrder({
          budget: budget.value,
          items: recommendation.value.selected.map(r => ({ sku: r.sku, quantity: r.quantity }))
        })
      } catch (err) {
        submitError.value = err.response?.data?.detail || err.message
      } finally {
        submitting.value = false
      }
    }

    // Keep Place Order disabled after a successful submit until the user changes
    // the plan, so a second click can't silently create a duplicate order.
    watch([budget, excludedSkus], () => {
      placedOrder.value = null
    })

    onMounted(loadForecasts)

    return {
      t,
      loading,
      error,
      budget,
      maxBudget,
      recommendation,
      submitting,
      submitError,
      placedOrder,
      money,
      trendClass,
      formatDate,
      toggleExcluded,
      placeOrder,
      translateProductName
    }
  }
}
</script>

<style scoped>
.budget-card {
  display: flex;
  align-items: center;
  gap: 1rem;
  padding: 1rem 1.5rem;
  margin-bottom: 1.5rem;
}

.budget-label {
  font-size: 0.875rem;
  font-weight: 600;
  color: #64748b;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.budget-slider {
  flex: 1;
}

.budget-value {
  min-width: 110px;
  text-align: right;
  font-size: 1.25rem;
  font-weight: 700;
  color: #0f172a;
}

.place-order-btn {
  background: #0f172a;
  color: white;
  border: none;
  border-radius: 6px;
  padding: 0.5rem 1.25rem;
  font-weight: 600;
  cursor: pointer;
}

.place-order-btn:disabled {
  background: #cbd5e1;
  cursor: not-allowed;
}

.submit-error {
  margin: 0 1.5rem 1rem;
}

.empty-note {
  padding: 1.5rem;
  color: #64748b;
}

.confirmation {
  padding: 1.25rem 1.5rem;
  margin-bottom: 1.5rem;
  border-left: 4px solid #10b981;
}

.confirmation-details {
  display: flex;
  flex-wrap: wrap;
  gap: 1.5rem;
  margin: 0.75rem 0;
  color: #64748b;
}

.confirmation-details strong {
  color: #0f172a;
}

tr.dimmed td {
  opacity: 0.5;
}

.partial-badge {
  margin-left: 0.5rem;
  font-size: 0.7rem;
}

.not-funded {
  margin-left: 0.5rem;
  font-size: 0.813rem;
  color: #64748b;
}
</style>
