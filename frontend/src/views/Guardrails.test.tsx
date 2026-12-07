import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'
import { markerLeftPct } from '../guardrails.ts'
import {
  ACCOUNTS,
  BRIDGE,
  GUARDRAILS,
  UNCLASSIFIED_ACCOUNTS,
} from '../test/fixtures.ts'
import { stubApi } from '../test/stubs.ts'
import Guardrails from './Guardrails.tsx'

// The same evaluation at a $60,000.00/yr what-if: 4.00% breaches the upper
// rail, so the capital-preservation rule fires.
const GUARDRAILS_AT_60K = {
  ...GUARDRAILS,
  spend: 60_000,
  rate: 0.04,
  zone: 'cut',
  raise_trigger: 2_551_020.41,
  cut_trigger: 1_700_680.27,
}

beforeEach(() => {
  stubApi({ '/api/guardrails': GUARDRAILS, '/api/accounts': ACCOUNTS })
})

describe('KPI row', () => {
  it('shows the investable portfolio, planned spend, and colored rate', async () => {
    render(<Guardrails />)

    const rate = await screen.findByTestId('guardrails-rate')
    expect(rate).toHaveTextContent('3.00%')
    expect(rate).toHaveClass('text-accent')
    expect(screen.getByText('$1,500,000.00')).toBeInTheDocument()
    expect(screen.getByText('$45,000.00')).toBeInTheDocument()
  })

  it('shows the 4% sanity ceiling, not as a binding rule', async () => {
    render(<Guardrails />)

    expect(await screen.findByText(/4% ceiling \$60,000\.00/)).toBeInTheDocument()
  })
})

describe('three-zone band', () => {
  it('labels the zones and both rails at two decimals', async () => {
    render(<Guardrails />)

    expect(await screen.findByText('CUT 10%')).toBeInTheDocument()
    expect(screen.getByText('HOLD')).toBeInTheDocument()
    expect(screen.getByText('RAISE 10%')).toBeInTheDocument()
    expect(screen.getByText('upper guardrail 3.53%')).toBeInTheDocument()
    expect(screen.getByText('lower guardrail 2.35%')).toBeInTheDocument()
  })

  it('places the marker at the current rate', async () => {
    render(<Guardrails />)

    const marker = await screen.findByTestId('guardrails-marker')
    expect(marker.style.left).toBe(`${markerLeftPct(0.03, 0.02352, 0.03528)}%`)
  })
})

describe('recommendation banner', () => {
  it('holds steady inside the band', async () => {
    render(<Guardrails />)

    const banner = await screen.findByTestId('guardrails-banner')
    expect(
      within(banner).getByText('Hold steady — keep spending $45,000.00'),
    ).toBeInTheDocument()
    expect(
      within(banner).getByText(
        "You're inside both guardrails. No change recommended.",
      ),
    ).toBeInTheDocument()
  })
})

describe('trigger cards', () => {
  it('names the raise and cut portfolio levels', async () => {
    render(<Guardrails />)

    const raise = await screen.findByTestId('guardrails-raise-trigger')
    expect(raise).toHaveTextContent('$1,913,265.31')
    expect(raise).toHaveTextContent(/raise spend ~10%/)
    const cut = screen.getByTestId('guardrails-cut-trigger')
    expect(cut).toHaveTextContent('$1,275,510.20')
    expect(cut).toHaveTextContent(/cut spend ~10%/)
  })
})

describe('spend slider', () => {
  it('derives its bounds from the band edges', async () => {
    render(<Guardrails />)

    const slider = await screen.findByTestId('guardrails-slider')
    // 0.5 × 2.352% × 1.5M → $17k; 1.5 × 3.528% × 1.5M → $80k
    expect(slider).toHaveAttribute('min', '17000')
    expect(slider).toHaveAttribute('max', '80000')
    expect(slider).toHaveAttribute('step', '1000')
    expect(slider).toHaveValue('45000')
  })

  it('refetches the evaluation at the dragged spend level', async () => {
    const routes: Record<string, unknown> = {
      '/api/guardrails': GUARDRAILS,
      '/api/accounts': ACCOUNTS,
    }
    const fetchMock = stubApi(routes)
    render(<Guardrails />)
    const slider = await screen.findByTestId('guardrails-slider')
    routes['/api/guardrails'] = GUARDRAILS_AT_60K

    fireEvent.change(slider, { target: { value: '60000' } })

    const rate = await screen.findByText('4.00%')
    expect(rate).toHaveClass('text-red')
    expect(fetchMock).toHaveBeenLastCalledWith('/api/guardrails?spend=60000')
    expect(
      screen.getByText('Trim spending ~10%'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'Your rate is above the upper guardrail — the capital-preservation rule kicks in.',
      ),
    ).toBeInTheDocument()
  })
})

describe('spend basis', () => {
  it('labels the target fallback with its months of history', async () => {
    render(<Guardrails />)

    expect(await screen.findByText('Planned spend')).toBeInTheDocument()
    expect(
      screen.getByText('2 of 12 months of spending history'),
    ).toBeInTheDocument()
  })

  it('labels a trailing-actual figure', async () => {
    stubApi({
      '/api/guardrails': {
        ...GUARDRAILS,
        spend: 36_000,
        rate: 0.024,
        spend_source: 'actual',
        spend_months: 12,
      },
      '/api/accounts': ACCOUNTS,
    })
    render(<Guardrails />)

    expect(await screen.findByText('Trailing 12-mo spend')).toBeInTheDocument()
    expect(screen.getByText('actual spending, last 12 months')).toBeInTheDocument()
  })

  it('labels an annualized figure with the months behind it', async () => {
    // Five months of actuals at 5,000 read as 60,000 a year — not as
    // the 45,000 target they are running above.
    stubApi({
      '/api/guardrails': {
        ...GUARDRAILS_AT_60K,
        spend_source: 'annualized',
        spend_months: 5,
      },
      '/api/accounts': ACCOUNTS,
    })
    render(<Guardrails />)

    expect(await screen.findByText('Annualized spend')).toBeInTheDocument()
    expect(screen.getByText('annualized from 5 of 12 months')).toBeInTheDocument()
    expect(screen.queryByText('Planned spend')).not.toBeInTheDocument()
  })

  it('labels a what-if evaluation with no history note', async () => {
    stubApi({
      '/api/guardrails': { ...GUARDRAILS_AT_60K, spend_source: 'what_if' },
      '/api/accounts': ACCOUNTS,
    })
    render(<Guardrails />)

    expect(await screen.findByText('What-if spend')).toBeInTheDocument()
    expect(
      screen.queryByText(/months of spending history/),
    ).not.toBeInTheDocument()
  })
})

describe('drawdown status', () => {
  it('marks a pre-drawdown zone as a readiness check', async () => {
    render(<Guardrails />)

    expect(
      await screen.findByText("Readiness — drawdown hasn't started"),
    ).toBeInTheDocument()
  })

  it('marks a live zone with its start date', async () => {
    stubApi({
      '/api/guardrails': { ...GUARDRAILS, drawdown_start: '2026-01-01' },
      '/api/accounts': ACCOUNTS,
    })
    render(<Guardrails />)

    expect(
      await screen.findByText('Live — drawdown since 2026-01-01'),
    ).toBeInTheDocument()
  })
})

describe('anchor', () => {
  it('names the anchor rate and its mode', async () => {
    render(<Guardrails />)

    expect(
      await screen.findByText('Anchor 2.94% · stamps at drawdown'),
    ).toBeInTheDocument()
  })

  it('shows the entered rate beside a stamped one', async () => {
    stubApi({
      '/api/guardrails': {
        ...GUARDRAILS,
        drawdown_start: '2026-01-01',
        initial_rate: 0.024,
        entered_rate: 0.05,
        stamped_rate: 0.024,
      },
      '/api/accounts': ACCOUNTS,
    })
    render(<Guardrails />)

    expect(
      await screen.findByText(
        'Anchor 2.40% stamped at drawdown · entered 5.00%',
      ),
    ).toBeInTheDocument()
  })
})

describe('bridge guardrail', () => {
  const stubBridge = (
    bridge: Record<string, unknown> = {},
    guardrails: Record<string, unknown> = {},
  ) =>
    stubApi({
      '/api/guardrails': {
        ...GUARDRAILS,
        ...guardrails,
        bridge: { ...BRIDGE, ...bridge },
      },
      '/api/accounts': ACCOUNTS,
    })

  it('is absent when no account is gated', async () => {
    render(<Guardrails />)

    await screen.findByTestId('guardrails-rate')
    expect(screen.queryByTestId('guardrails-bridge')).not.toBeInTheDocument()
  })

  it('shows accessible assets against the spending due before the unlock', async () => {
    stubBridge()
    render(<Guardrails />)

    const section = await screen.findByTestId('guardrails-bridge')
    expect(within(section).getByText('Bridge to age 59.5')).toBeInTheDocument()
    expect(within(section).getByText('$850,000.00')).toBeInTheDocument()
    // The need is also the cut trigger at a 1.00× threshold, so it is
    // read from its own KPI.
    expect(screen.getByTestId('guardrails-bridge-need')).toHaveTextContent(
      '$647,500.00',
    )
    expect(
      within(section).getByText('9.3 years to 2036, at zero growth'),
    ).toBeInTheDocument()
  })

  it('reports coverage at the plan and at the floor', async () => {
    stubBridge()
    render(<Guardrails />)

    const coverage = await screen.findByTestId('guardrails-bridge-coverage')
    expect(coverage).toHaveTextContent('1.31×')
    expect(coverage).toHaveClass('text-accent')
    expect(screen.getByText('floor 3.06×')).toBeInTheDocument()
  })

  it('holds when the bridge is covered', async () => {
    stubBridge()
    render(<Guardrails />)

    const banner = await screen.findByTestId('guardrails-bridge-banner')
    expect(banner).toHaveTextContent('The bridge is covered')
    expect(banner).toHaveClass('border-accent', 'bg-green-soft')
  })

  it('turns red when the plan is not covered', async () => {
    stubBridge({ zone: 'cut', coverage: 0.92 })
    render(<Guardrails />)

    const banner = await screen.findByTestId('guardrails-bridge-banner')
    expect(banner).toHaveTextContent('Trim spending ~10%')
    expect(banner).toHaveClass('border-red', 'bg-red-soft')
    expect(screen.getByTestId('guardrails-bridge-coverage')).toHaveClass('text-red')
  })

  it('says a cut no longer fixes an uncovered floor', async () => {
    stubBridge({ zone: 'floor_short', coverage: 0.4, floor_coverage: 0.93 })
    render(<Guardrails />)

    const banner = await screen.findByTestId('guardrails-bridge-banner')
    expect(banner).toHaveTextContent('Even floor spending is not covered')
    expect(banner).toHaveTextContent(/cut no longer fixes/)
    expect(banner).toHaveClass('border-red', 'bg-red-soft')
  })

  it('names the accessible-asset level where each zone flips', async () => {
    stubBridge()
    render(<Guardrails />)

    const raise = await screen.findByTestId('guardrails-bridge-raise-trigger')
    expect(raise).toHaveTextContent('$971,250.00')
    const cut = screen.getByTestId('guardrails-bridge-cut-trigger')
    expect(cut).toHaveTextContent('$647,500.00')
    const floor = screen.getByTestId('guardrails-bridge-floor-trigger')
    expect(floor).toHaveTextContent('$277,500.00')
    expect(floor).toHaveTextContent('$30,000.00/yr')
    expect(floor).toHaveTextContent('mandatory envelopes')
  })

  it('names a floor entered on the plan', async () => {
    stubBridge({ floor_source: 'plan' })
    render(<Guardrails />)

    const floor = await screen.findByTestId('guardrails-bridge-floor-trigger')
    expect(floor).toHaveTextContent('set on the plan')
  })

  it('says the triggers hold for this year only', async () => {
    stubBridge()
    render(<Guardrails />)

    const section = await screen.findByTestId('guardrails-bridge')
    expect(
      within(section).getByText(/These levels are for 2026 only/),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(/not permanent safe levels/),
    ).toBeInTheDocument()
  })

  it('leaves out the floor when there is none', async () => {
    stubBridge({
      floor: null,
      floor_source: null,
      floor_need: null,
      floor_coverage: null,
      floor_trigger: null,
    })
    render(<Guardrails />)

    await screen.findByTestId('guardrails-bridge')
    expect(
      screen.queryByTestId('guardrails-bridge-floor-trigger'),
    ).not.toBeInTheDocument()
    expect(screen.queryByText(/^floor /)).not.toBeInTheDocument()
  })

  it('calls out the bridge when it is the binding guardrail', async () => {
    stubBridge({ zone: 'cut', coverage: 0.92 }, { binding: 'bridge' })
    render(<Guardrails />)

    const section = await screen.findByTestId('guardrails-bridge')
    expect(within(section).getByText('Binding')).toBeInTheDocument()
    expect(
      within(screen.getByTestId('guardrails-banner')).queryByText('Binding'),
    ).not.toBeInTheDocument()
  })

  it('calls out the rate when it is the binding guardrail', async () => {
    stubBridge({}, { zone: 'cut', rate: 0.04, binding: 'rate' })
    render(<Guardrails />)

    const section = await screen.findByTestId('guardrails-bridge')
    expect(within(section).queryByText('Binding')).not.toBeInTheDocument()
    expect(
      within(screen.getByTestId('guardrails-banner')).getByText('Binding'),
    ).toBeInTheDocument()
  })

  it('calls out neither when the two agree', async () => {
    stubBridge()
    render(<Guardrails />)

    await screen.findByTestId('guardrails-bridge')
    expect(screen.queryByText('Binding')).not.toBeInTheDocument()
  })

  it('follows the slider like the rate does', async () => {
    const routes: Record<string, unknown> = {
      '/api/guardrails': { ...GUARDRAILS, bridge: BRIDGE },
      '/api/guardrails?spend=60000': {
        ...GUARDRAILS_AT_60K,
        bridge: { ...BRIDGE, need: 555_000, coverage: 1.53153, zone: 'raise' },
      },
      '/api/accounts': ACCOUNTS,
    }
    stubApi(routes)
    render(<Guardrails />)

    fireEvent.change(await screen.findByTestId('guardrails-slider'), {
      target: { value: '60000' },
    })

    const banner = await screen.findByTestId('guardrails-bridge-banner')
    expect(
      await within(banner).findByText('The bridge has room to raise ~10%'),
    ).toBeInTheDocument()
    expect(screen.getByTestId('guardrails-bridge-need')).toHaveTextContent(
      '$555,000.00',
    )
  })
})

describe('empty state', () => {
  it('points at the Assumptions card until a plan and balances exist', async () => {
    stubApi({ '/api/guardrails': null, '/api/accounts': ACCOUNTS })
    render(
      <MemoryRouter>
        <Guardrails />
      </MemoryRouter>,
    )

    const empty = await screen.findByTestId('guardrails-empty')
    expect(empty).toHaveTextContent(/spend plan/i)
    const link = within(empty).getByRole('link', { name: /assumptions card/i })
    expect(link).toHaveAttribute('href', '/settings')
    expect(screen.queryByTestId('guardrails-rate')).not.toBeInTheDocument()
  })

  it('points at account classification when nothing is investable', async () => {
    stubApi({
      '/api/guardrails': null,
      '/api/accounts': UNCLASSIFIED_ACCOUNTS,
    })
    render(<Guardrails />)

    const empty = await screen.findByTestId('guardrails-empty')
    expect(empty).toHaveTextContent(/marked investable/i)
    expect(empty).toHaveTextContent(/Settings & data/)
    expect(empty).not.toHaveTextContent(/Ledger entries/)
  })

  it('ignores inactive accounts when looking for an investable one', async () => {
    const inactive = ACCOUNTS.map((account) => ({ ...account, active: false }))
    stubApi({ '/api/guardrails': null, '/api/accounts': inactive })
    render(<Guardrails />)

    expect(await screen.findByTestId('guardrails-empty')).toHaveTextContent(
      /marked investable/i,
    )
  })
})

describe('responsive layout', () => {
  it('stacks the trigger cards into one column on narrow screens', async () => {
    render(<Guardrails />)

    const raise = await screen.findByTestId('guardrails-raise-trigger')
    expect(raise.parentElement).toHaveClass('grid-cols-1', 'sm:grid-cols-2')
  })
})
