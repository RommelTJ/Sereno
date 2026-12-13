import { useState } from 'react'
import { FUND_EMOJI_OPTIONS } from '../emoji.ts'
import type { NewFund } from '../funds.ts'
import { newFund } from '../funds.ts'
import EmojiSelect from './EmojiSelect.tsx'
import { FieldLabel } from './SpendingForm.tsx'

const inputClasses =
  'mt-1 w-full rounded-input border border-input-border bg-card px-3 py-2.5 text-sm'

function NewFundForm({ onAdd }: { onAdd: (input: NewFund) => Promise<void> }) {
  const [name, setName] = useState('')
  const [emoji, setEmoji] = useState('')
  const [target, setTarget] = useState('')
  const [saved, setSaved] = useState('')
  const [date, setDate] = useState('')
  const [monthly, setMonthly] = useState('')
  const [details, setDetails] = useState('')
  const [adding, setAdding] = useState(false)

  const handleAdd = async () => {
    const input = newFund(name, emoji, target, saved, date, monthly, details)
    if (!input) return
    setAdding(true)
    try {
      await onAdd(input)
      setName('')
      setEmoji('')
      setTarget('')
      setSaved('')
      setDate('')
      setMonthly('')
      setDetails('')
    } finally {
      setAdding(false)
    }
  }

  return (
    <section
      data-testid="new-fund-form"
      className="mt-4 rounded-[14px] border border-dashed border-[#d4cdbf] bg-[#faf8f3] p-[18px]"
    >
      <h2 className="mb-3 text-[13px] font-bold">+ New fund or goal</h2>
      <div className="grid grid-cols-1 gap-[11px] sm:grid-cols-[2fr_1fr_1fr_1fr]">
        <label htmlFor="new-fund-name" className="block">
          <FieldLabel text="Name" />
          <input
            id="new-fund-name"
            className={inputClasses}
            placeholder="e.g. Vacation"
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </label>
        <EmojiSelect
          id="new-fund-emoji"
          value={emoji}
          options={FUND_EMOJI_OPTIONS}
          onChange={setEmoji}
        />
        <label htmlFor="new-fund-target" className="block">
          <FieldLabel text="Target $" />
          <input
            id="new-fund-target"
            className={`num ${inputClasses}`}
            placeholder="0"
            value={target}
            onChange={(event) => setTarget(event.target.value)}
          />
        </label>
        <label htmlFor="new-fund-saved" className="block">
          <FieldLabel text="Saved $" />
          <input
            id="new-fund-saved"
            className={`num ${inputClasses}`}
            placeholder="0"
            value={saved}
            onChange={(event) => setSaved(event.target.value)}
          />
        </label>
      </div>
      <label htmlFor="new-fund-details" className="mt-[11px] block">
        <FieldLabel text="Notes" />
        <textarea
          id="new-fund-details"
          rows={2}
          className={inputClasses}
          value={details}
          onChange={(event) => setDetails(event.target.value)}
        />
      </label>
      <div className="mt-[11px] grid grid-cols-1 items-end gap-[11px] sm:grid-cols-[1.4fr_1fr_auto]">
        <div>
          <label htmlFor="new-fund-date">
            <FieldLabel text="Target date" />
          </label>{' '}
          <span className="text-[11px] font-semibold text-faint">
            · blank = sinking fund
          </span>
          <input
            id="new-fund-date"
            type="date"
            className={inputClasses}
            value={date}
            onChange={(event) => setDate(event.target.value)}
          />
        </div>
        <label htmlFor="new-fund-monthly" className="block">
          <FieldLabel text="$ / month" />
          <input
            id="new-fund-monthly"
            className={`num ${inputClasses}`}
            placeholder="0"
            value={monthly}
            onChange={(event) => setMonthly(event.target.value)}
          />
        </label>
        <button
          type="button"
          disabled={adding}
          onClick={() => void handleAdd()}
          className="h-[42px] cursor-pointer rounded-[10px] bg-accent px-[18px] text-[13.5px] font-bold text-white disabled:opacity-60"
        >
          + Add
        </button>
      </div>
    </section>
  )
}

export default NewFundForm
