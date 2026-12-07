import type { DragEndEvent } from '@dnd-kit/core'
import {
  closestCenter,
  DndContext,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
} from '@dnd-kit/core'
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { GripVertical } from 'lucide-react'
import { useEffect, useState } from 'react'
import type {
  Account,
  AccountClassificationInput,
  AccountInput,
  Assumption,
  Category,
  CategoryInput,
  LedgerMonth,
  Mortgage,
  MortgageInput,
  QuickLink,
  QuickLinkInput,
  SocialSecurityEntry,
  SocialSecurityInput,
  SpendBand,
  SpendBandInput,
  SpendPlan,
  SpendScheduleInput,
  TaxParam,
  TaxParamBody,
  TaxParamInput,
} from '../api.ts'
import {
  archiveCategory,
  createAccount,
  createAssumption,
  createCategory,
  createMortgage,
  createSocialSecurity,
  createQuickLink,
  createSpendBands,
  createSpendPlan,
  createTaxParam,
  deactivateAccount,
  deleteQuickLink,
  fetchAccounts,
  fetchAssumptions,
  fetchCategories,
  fetchLedger,
  fetchMortgage,
  fetchQuickLinks,
  fetchSocialSecurity,
  fetchSpendBands,
  fetchSpendPlan,
  fetchTaxParams,
  updateAccount,
  updateAccountOrder,
  updateCategory,
  updateCategoryOrder,
  updateCategoryPlan,
  updateQuickLink,
  updateQuickLinkOrder,
  updateTaxParam,
} from '../api.ts'
import EmojiSelect from '../components/EmojiSelect.tsx'
import GhostButton from '../components/GhostButton.tsx'
import { bandLabel, bandProblem, scheduleChanged } from '../spendBands.ts'
import { FieldLabel } from '../components/SpendingForm.tsx'
import { ASSET_EMOJI_OPTIONS, EMOJI_OPTIONS } from '../emoji.ts'
import { formatUsd, todayIso } from '../ledger.ts'
import { formatMortgageRate } from '../mortgage.ts'
import { useNetWorth } from '../netWorth.ts'
import type {
  AccountRow,
  AssumptionsEdit,
  EnvelopeEdit,
  TaxFormValues,
} from '../settings.ts'
import {
  accountInput,
  accountRows,
  applyOrder,
  assumptionsEdits,
  assumptionsFormValues,
  bracketLabel,
  ANCHOR_MODE_OPTIONS,
  anchorModeLabel,
  bridgeThresholdsCopy,
  EMPTY_BRACKET,
  stateTreatmentLabel,
  classificationInput,
  classificationValues,
  envelopeEdits,
  envelopeInput,
  formatPct,
  formatRate,
  guardrailPreview,
  KIND_OPTIONS,
  mortgageAccounts,
  mortgageEdit,
  mortgageFormValues,
  OWNER_OPTIONS,
  PRIORITY_OPTIONS,
  quickLinkInput,
  socialSecurityEdits,
  socialSecurityFormValues,
  TAX_TREATMENT_OPTIONS,
  taxFormValues,
  taxParamBody,
} from '../settings.ts'

interface SettingsData {
  accounts: Account[]
  ledger: LedgerMonth[]
  categories: Category[]
  quickLinks: QuickLink[]
  assumption: Assumption | null
  spendPlan: SpendPlan | null
  socialSecurity: SocialSecurityEntry[]
  taxParams: TaxParam[]
  mortgage: Mortgage | null
  spendBands: SpendBand[]
}

function Card({
  title,
  hint,
  action,
  testId,
  children,
}: {
  title: string
  hint?: string
  action?: React.ReactNode
  testId?: string
  children: React.ReactNode
}) {
  return (
    <div
      data-testid={testId}
      className="rounded-card border border-card-border bg-card p-[22px]"
    >
      <div className="flex items-center justify-between">
        <p className="text-[13px] font-bold">
          {title}
          {hint && (
            <span className="font-medium text-[11.5px] text-muted-2">
              {' '}
              {hint}
            </span>
          )}
        </p>
        {action}
      </div>
      {children}
    </div>
  )
}

function EditButton({ onClick }: { onClick: () => void }) {
  return <GhostButton label="Edit" onClick={onClick} />
}

function SaveButton({
  disabled,
  onClick,
}: {
  disabled: boolean
  onClick: () => void
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className="cursor-pointer rounded-[8px] bg-accent px-3 py-1 text-[11.5px] font-bold text-white disabled:opacity-60"
    >
      Save
    </button>
  )
}

function EditField({
  id,
  label,
  value,
  onChange,
  type = 'text',
}: {
  id: string
  label: string
  value: string
  onChange: (value: string) => void
  type?: 'text' | 'date'
}) {
  return (
    <label htmlFor={id} className="block">
      <FieldLabel text={label} />
      <input
        id={id}
        type={type}
        className="num mt-1 w-full rounded-input border border-input-border bg-card px-3 py-2 text-sm"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  )
}

function SelectField({
  id,
  label,
  value,
  options,
  onChange,
}: {
  id: string
  label: string
  value: string
  options: { value: string; label: string }[]
  onChange: (value: string) => void
}) {
  return (
    <label htmlFor={id} className="block">
      <FieldLabel text={label} />
      <select
        id={id}
        className="mt-1 w-full rounded-input border border-input-border bg-card px-3 py-2 text-sm"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  )
}

// One drag-and-drop scope: the rows of a single card. The pointer sensor
// covers mouse and touch (the handle is touch-action: none so iOS drags
// instead of scrolling); the keyboard sensor makes the handles operable
// by keyboard. Dropping reports the card's full new id order.
function SortableRows({
  ids,
  onReorder,
  children,
}: {
  ids: number[]
  onReorder: (ids: number[]) => Promise<void>
  children: React.ReactNode
}) {
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    }),
  )

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event
    if (!over || active.id === over.id) {
      return
    }
    const from = ids.indexOf(Number(active.id))
    const to = ids.indexOf(Number(over.id))
    void onReorder(arrayMove(ids, from, to))
  }

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={closestCenter}
      onDragEnd={handleDragEnd}
    >
      <SortableContext items={ids} strategy={verticalListSortingStrategy}>
        {children}
      </SortableContext>
    </DndContext>
  )
}

function DragHandle({
  name,
  attributes,
  listeners,
}: {
  name: string
  attributes: ReturnType<typeof useSortable>['attributes']
  listeners: ReturnType<typeof useSortable>['listeners']
}) {
  return (
    <button
      type="button"
      aria-label={`Reorder ${name}`}
      {...attributes}
      {...listeners}
      className="cursor-grab touch-none text-muted-2"
    >
      <GripVertical size={14} />
    </button>
  )
}

function AccountRowItem({
  row,
  testId,
  onClassify,
  onDeactivate,
}: {
  row: AccountRow
  testId: string
  onClassify?: (
    accountId: number,
    input: AccountClassificationInput,
  ) => Promise<void>
  onDeactivate: (accountId: number) => Promise<void>
}) {
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [values, setValues] = useState(() => classificationValues(row.account))
  const { attributes, listeners, setNodeRef, transform, transition } =
    useSortable({ id: row.id })

  const set = (key: 'kind' | 'taxTreatment' | 'priority' | 'accessAge' | 'owner') =>
    (value: string) => setValues((current) => ({ ...current, [key]: value }))

  const startEditing = () => {
    setValues(classificationValues(row.account))
    setEditing(true)
  }

  const save = async () => {
    const input = classificationInput(values)
    if (!input || !onClassify) {
      return
    }
    setSaving(true)
    try {
      await onClassify(row.id, input)
      setEditing(false)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      data-testid={testId}
      className="flex items-center justify-between gap-3 border-b border-hairline-2 py-[11px] text-[13px] last:border-b-0"
    >
      {editing ? (
        <div className="flex flex-1 flex-wrap items-end justify-end gap-2">
          <SelectField
            id={`account-kind-${row.id}`}
            label="Kind"
            value={values.kind}
            options={KIND_OPTIONS}
            onChange={set('kind')}
          />
          <SelectField
            id={`account-tax-${row.id}`}
            label="Tax treatment"
            value={values.taxTreatment}
            options={TAX_TREATMENT_OPTIONS}
            onChange={set('taxTreatment')}
          />
          <label htmlFor={`account-investable-${row.id}`} className="block">
            <FieldLabel text="Investable" />
            <input
              id={`account-investable-${row.id}`}
              type="checkbox"
              checked={values.investable}
              onChange={(event) =>
                setValues((current) => ({
                  ...current,
                  investable: event.target.checked,
                }))
              }
              className="mt-3 block size-4 accent-accent"
            />
          </label>
          <SelectField
            id={`account-priority-${row.id}`}
            label="Withdrawal priority"
            value={values.priority}
            options={PRIORITY_OPTIONS}
            onChange={set('priority')}
          />
          <EditField
            id={`account-access-age-${row.id}`}
            label="Access age"
            value={values.accessAge}
            onChange={set('accessAge')}
          />
          <SelectField
            id={`account-owner-${row.id}`}
            label="Owner"
            value={values.owner}
            options={OWNER_OPTIONS}
            onChange={set('owner')}
          />
          <SaveButton disabled={saving} onClick={() => void save()} />
        </div>
      ) : (
        <>
          <div className="flex items-center gap-2">
            <DragHandle
              name={row.name}
              attributes={attributes}
              listeners={listeners}
            />
            <p className="font-semibold">
              <span className="mr-2">{row.emoji}</span>
              <span>{row.name}</span>
            </p>
          </div>
          <div className="flex items-center gap-3">
            <p className={`num font-bold ${row.negative ? 'text-red' : ''}`}>
              {row.value}
            </p>
            {onClassify && <EditButton onClick={startEditing} />}
            <GhostButton
              label="Deactivate"
              onClick={() => void onDeactivate(row.id)}
            />
          </div>
        </>
      )}
    </div>
  )
}

function AccountsCard({
  title,
  testId,
  rowTestId,
  idPrefix,
  liability,
  rows,
  onAdd,
  onClassify,
  onDeactivate,
  onReorder,
}: {
  title: string
  testId: string
  rowTestId: string
  idPrefix: string
  liability: boolean
  rows: AccountRow[]
  onAdd: (input: AccountInput) => Promise<void>
  onClassify?: (
    accountId: number,
    input: AccountClassificationInput,
  ) => Promise<void>
  onDeactivate: (accountId: number) => Promise<void>
  onReorder: (ids: number[]) => Promise<void>
}) {
  const [values, setValues] = useState({ name: '', emoji: '', initialValue: '' })
  const [adding, setAdding] = useState(false)

  const set = (key: keyof typeof values) => (value: string) =>
    setValues((current) => ({ ...current, [key]: value }))

  const add = async () => {
    const input = accountInput(values, liability)
    if (!input) {
      return
    }
    setAdding(true)
    try {
      await onAdd(input)
      setValues({ name: '', emoji: '', initialValue: '' })
    } finally {
      setAdding(false)
    }
  }

  return (
    <Card title={title} testId={testId}>
      <div className="mt-2">
        {rows.length === 0 && (
          <p className="text-[12.5px] leading-8 text-muted-2">none yet</p>
        )}
        <SortableRows ids={rows.map((row) => row.id)} onReorder={onReorder}>
          {rows.map((row) => (
            <AccountRowItem
              key={row.id}
              row={row}
              testId={rowTestId}
              onClassify={onClassify}
              onDeactivate={onDeactivate}
            />
          ))}
        </SortableRows>
      </div>
      <div className="mt-4 grid grid-cols-1 items-end gap-[11px] border-t border-hairline-2 pt-4 sm:grid-cols-[1fr_1fr_1fr_auto]">
        <EditField
          id={`${idPrefix}-name`}
          label="Name"
          value={values.name}
          onChange={set('name')}
        />
        <EmojiSelect
          id={`${idPrefix}-emoji`}
          value={values.emoji}
          options={ASSET_EMOJI_OPTIONS}
          onChange={set('emoji')}
        />
        <EditField
          id={`${idPrefix}-value`}
          label="Initial value"
          value={values.initialValue}
          onChange={set('initialValue')}
        />
        <button
          type="button"
          disabled={adding}
          onClick={() => void add()}
          className="cursor-pointer rounded-[8px] bg-accent px-3 py-2 text-[11.5px] font-bold text-white disabled:opacity-60"
        >
          + Add
        </button>
      </div>
    </Card>
  )
}

function QuickLinkRow({
  link,
  onSave,
  onDelete,
}: {
  link: QuickLink
  onSave: (quickLinkId: number, input: QuickLinkInput) => Promise<void>
  onDelete: (quickLinkId: number) => Promise<void>
}) {
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [values, setValues] = useState({ label: '', url: '' })
  const { attributes, listeners, setNodeRef, transform, transition } =
    useSortable({ id: link.id })

  const set = (key: keyof typeof values) => (value: string) =>
    setValues((current) => ({ ...current, [key]: value }))

  const startEditing = () => {
    setValues({ label: link.label, url: link.url })
    setEditing(true)
  }

  const save = async () => {
    const input = quickLinkInput(values)
    if (!input) {
      return
    }
    setSaving(true)
    try {
      await onSave(link.id, input)
      setEditing(false)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      data-testid="settings-quick-link-row"
      className="flex items-center justify-between gap-3 border-b border-hairline-2 py-[11px] text-[13px] last:border-b-0"
    >
      {editing ? (
        <div className="flex flex-1 flex-wrap items-end justify-end gap-2">
          <EditField
            id={`quick-link-label-${link.id}`}
            label="Label"
            value={values.label}
            onChange={set('label')}
          />
          <EditField
            id={`quick-link-url-${link.id}`}
            label="URL"
            value={values.url}
            onChange={set('url')}
          />
          <SaveButton disabled={saving} onClick={() => void save()} />
        </div>
      ) : (
        <>
          <div className="flex shrink-0 items-center gap-2">
            <DragHandle
              name={link.label}
              attributes={attributes}
              listeners={listeners}
            />
            <p className="font-semibold">{link.label}</p>
          </div>
          <div className="flex min-w-0 items-center gap-3">
            <p className="truncate text-muted-2">{link.url}</p>
            <EditButton onClick={startEditing} />
            <GhostButton
              label="Delete"
              onClick={() => void onDelete(link.id)}
            />
          </div>
        </>
      )}
    </div>
  )
}

function QuickLinksCard({
  links,
  onAdd,
  onSave,
  onDelete,
  onReorder,
}: {
  links: QuickLink[]
  onAdd: (input: QuickLinkInput) => Promise<void>
  onSave: (quickLinkId: number, input: QuickLinkInput) => Promise<void>
  onDelete: (quickLinkId: number) => Promise<void>
  onReorder: (ids: number[]) => Promise<void>
}) {
  const [values, setValues] = useState({ label: '', url: '' })
  const [adding, setAdding] = useState(false)

  const set = (key: keyof typeof values) => (value: string) =>
    setValues((current) => ({ ...current, [key]: value }))

  const add = async () => {
    const input = quickLinkInput(values)
    if (!input) {
      return
    }
    setAdding(true)
    try {
      await onAdd(input)
      setValues({ label: '', url: '' })
    } finally {
      setAdding(false)
    }
  }

  return (
    <Card
      title="Quick links"
      testId="quick-links-card"
    >
      <div className="mt-2">
        {links.length === 0 && (
          <p className="text-[12.5px] leading-8 text-muted-2">no links yet</p>
        )}
        <SortableRows ids={links.map((link) => link.id)} onReorder={onReorder}>
          {links.map((link) => (
            <QuickLinkRow
              key={link.id}
              link={link}
              onSave={onSave}
              onDelete={onDelete}
            />
          ))}
        </SortableRows>
      </div>
      <div className="mt-4 grid grid-cols-1 items-end gap-[11px] border-t border-hairline-2 pt-4 sm:grid-cols-[1fr_2fr_auto]">
        <EditField
          id="quick-link-label"
          label="Label"
          value={values.label}
          onChange={set('label')}
        />
        <EditField
          id="quick-link-url"
          label="URL"
          value={values.url}
          onChange={set('url')}
        />
        <button
          type="button"
          disabled={adding}
          onClick={() => void add()}
          className="cursor-pointer rounded-[8px] bg-accent px-3 py-2 text-[11.5px] font-bold text-white disabled:opacity-60"
        >
          + Add
        </button>
      </div>
    </Card>
  )
}

function ConfigLine({
  label,
  value,
}: {
  label: string
  value: string
}) {
  return (
    <p className="text-[12.5px] leading-8 text-muted">
      {label} <b className="num text-ink">{value}</b>
    </p>
  )
}

function EnvelopeRow({
  category,
  onSave,
  onArchive,
}: {
  category: Category
  onSave: (categoryId: number, edit: EnvelopeEdit) => Promise<void>
  onArchive: (categoryId: number) => Promise<void>
}) {
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [values, setValues] = useState({
    name: '',
    emoji: '',
    planned: '',
    mandatory: false,
  })
  const { attributes, listeners, setNodeRef, transform, transition } =
    useSortable({ id: category.id })

  const set = (key: 'name' | 'emoji' | 'planned') => (value: string) =>
    setValues((current) => ({ ...current, [key]: value }))

  const startEditing = () => {
    setValues({
      name: category.name,
      emoji: category.emoji ?? '',
      planned: String(category.planned),
      mandatory: category.is_mandatory,
    })
    setEditing(true)
  }

  const save = async () => {
    const edit = envelopeEdits(values, category)
    if (!edit) {
      return
    }
    setSaving(true)
    try {
      await onSave(category.id, edit)
      setEditing(false)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      data-testid="settings-envelope-row"
      className="flex items-center justify-between gap-3 border-b border-hairline-2 py-[11px] text-[13px] last:border-b-0"
    >
      {editing ? (
        <div className="flex flex-1 flex-wrap items-end justify-end gap-2">
          <EditField
            id={`envelope-name-${category.id}`}
            label="Name"
            value={values.name}
            onChange={set('name')}
          />
          <EmojiSelect
            id={`envelope-emoji-${category.id}`}
            value={values.emoji}
            options={EMOJI_OPTIONS}
            onChange={set('emoji')}
          />
          <EditField
            id={`envelope-planned-${category.id}`}
            label="$ / month"
            value={values.planned}
            onChange={set('planned')}
          />
          <label htmlFor={`envelope-mandatory-${category.id}`} className="block">
            <FieldLabel text="Mandatory" />
            <input
              id={`envelope-mandatory-${category.id}`}
              type="checkbox"
              checked={values.mandatory}
              onChange={(event) =>
                setValues((current) => ({
                  ...current,
                  mandatory: event.target.checked,
                }))
              }
              className="mt-3 block size-4 accent-accent"
            />
          </label>
          <SaveButton disabled={saving} onClick={() => void save()} />
        </div>
      ) : (
        <>
          <div className="flex items-center gap-2">
            <DragHandle
              name={category.name}
              attributes={attributes}
              listeners={listeners}
            />
            <p className="font-semibold">
              <span className="mr-2">{category.emoji ?? '🧾'}</span>
              <span>{category.name}</span>
            </p>
          </div>
          <div className="flex items-center gap-3">
            <p className="num font-bold">{formatUsd(category.planned)} / mo</p>
            <EditButton onClick={startEditing} />
            <GhostButton
              label="Archive"
              onClick={() => void onArchive(category.id)}
            />
          </div>
        </>
      )}
    </div>
  )
}

function EnvelopesCard({
  categories,
  onAdd,
  onSave,
  onArchive,
  onReorder,
}: {
  categories: Category[]
  onAdd: (input: CategoryInput) => Promise<void>
  onSave: (categoryId: number, edit: EnvelopeEdit) => Promise<void>
  onArchive: (categoryId: number) => Promise<void>
  onReorder: (ids: number[]) => Promise<void>
}) {
  const [values, setValues] = useState({
    name: '',
    emoji: '',
    planned: '',
    mandatory: false,
  })
  const [adding, setAdding] = useState(false)

  const set = (key: 'name' | 'emoji' | 'planned') => (value: string) =>
    setValues((current) => ({ ...current, [key]: value }))

  const add = async () => {
    const input = envelopeInput(values)
    if (!input) {
      return
    }
    setAdding(true)
    try {
      await onAdd(input)
      setValues({ name: '', emoji: '', planned: '', mandatory: false })
    } finally {
      setAdding(false)
    }
  }

  return (
    <Card
      title="Envelopes"
      testId="envelopes-card"
    >
      <div className="mt-2">
        {categories.length === 0 && (
          <p className="text-[12.5px] leading-8 text-muted-2">
            no envelopes yet
          </p>
        )}
        <SortableRows
          ids={categories.map((category) => category.id)}
          onReorder={onReorder}
        >
          {categories.map((category) => (
            <EnvelopeRow
              key={category.id}
              category={category}
              onSave={onSave}
              onArchive={onArchive}
            />
          ))}
        </SortableRows>
      </div>
      <div className="mt-4 grid grid-cols-1 items-end gap-[11px] border-t border-hairline-2 pt-4 sm:grid-cols-[1fr_1fr_1fr_auto_auto]">
        <EditField
          id="envelope-name"
          label="Name"
          value={values.name}
          onChange={set('name')}
        />
        <EmojiSelect
          id="envelope-emoji"
          value={values.emoji}
          options={EMOJI_OPTIONS}
          onChange={set('emoji')}
        />
        <EditField
          id="envelope-amount"
          label="$ / month"
          value={values.planned}
          onChange={set('planned')}
        />
        <label htmlFor="envelope-mandatory" className="block">
          <FieldLabel text="Mandatory" />
          <input
            id="envelope-mandatory"
            type="checkbox"
            checked={values.mandatory}
            onChange={(event) =>
              setValues((current) => ({
                ...current,
                mandatory: event.target.checked,
              }))
            }
            className="mt-3 block size-4 accent-accent"
          />
        </label>
        <button
          type="button"
          disabled={adding}
          onClick={() => void add()}
          className="cursor-pointer rounded-[8px] bg-accent px-3 py-2 text-[11.5px] font-bold text-white disabled:opacity-60"
        >
          + Add
        </button>
      </div>
    </Card>
  )
}

function AssumptionsCard({
  assumption,
  spendPlan,
  onSave,
}: {
  assumption: Assumption | null
  spendPlan: SpendPlan | null
  onSave: (edit: AssumptionsEdit) => Promise<void>
}) {
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [values, setValues] = useState(() =>
    assumptionsFormValues(assumption, spendPlan),
  )

  const startEditing = () => {
    setValues(assumptionsFormValues(assumption, spendPlan))
    setEditing(true)
  }

  const save = async () => {
    setSaving(true)
    try {
      await onSave(assumptionsEdits(values, assumption, spendPlan, todayIso()))
      setEditing(false)
    } finally {
      setSaving(false)
    }
  }

  const set = (key: keyof typeof values) => (value: string) =>
    setValues((current) => ({ ...current, [key]: value }))

  const preview = guardrailPreview(values)

  return (
    <Card
      title="Assumptions"
      testId="assumptions-card"
      action={
        editing ? (
          <SaveButton disabled={saving} onClick={() => void save()} />
        ) : (
          <EditButton onClick={startEditing} />
        )
      }
    >
      {editing ? (
        <div className="mt-3 grid grid-cols-1 gap-[11px] sm:grid-cols-2">
          <EditField
            id="assumption-return"
            label="Return %"
            value={values.returnPct}
            onChange={set('returnPct')}
          />
          <EditField
            id="assumption-inflation"
            label="Inflation %"
            value={values.inflationPct}
            onChange={set('inflationPct')}
          />
          <EditField
            id="assumption-eth"
            label="ETH growth %"
            value={values.ethGrowthPct}
            onChange={set('ethGrowthPct')}
          />
          <EditField
            id="assumption-staking"
            label="Staking yield %"
            value={values.stakingYieldPct}
            onChange={set('stakingYieldPct')}
          />
          <EditField
            id="assumption-spend"
            label="Spend $ / yr"
            value={values.spend}
            onChange={set('spend')}
          />
          <EditField
            id="assumption-initial-rate"
            label="Initial rate %"
            value={values.initialRatePct}
            onChange={set('initialRatePct')}
          />
          <EditField
            id="assumption-band"
            label="Guardrail band %"
            value={values.bandPct}
            onChange={set('bandPct')}
          />
          <EditField
            id="assumption-drawdown-start"
            label="Drawdown start"
            type="date"
            value={values.drawdownStart}
            onChange={set('drawdownStart')}
          />
          <SelectField
            id="assumption-anchor-mode"
            label="Anchor"
            value={values.anchorMode}
            options={ANCHOR_MODE_OPTIONS}
            onChange={(value) =>
              setValues((current) => ({
                ...current,
                anchorMode: value === 'fixed' ? 'fixed' : 'stamp_at_drawdown',
              }))
            }
          />
          <EditField
            id="assumption-floor"
            label="Floor $ / yr"
            value={values.floor}
            onChange={set('floor')}
          />
          <EditField
            id="assumption-bridge-cut"
            label="Bridge cut below ×"
            value={values.bridgeCutCoverage}
            onChange={set('bridgeCutCoverage')}
          />
          <EditField
            id="assumption-bridge-raise"
            label="Bridge raise above ×"
            value={values.bridgeRaiseCoverage}
            onChange={set('bridgeRaiseCoverage')}
          />
          {preview && (
            <p
              data-testid="band-preview"
              className="text-[11.5px] text-muted-2 sm:col-span-2"
            >
              {preview}
            </p>
          )}
        </div>
      ) : (
        <div className="mt-3">
          <ConfigLine
            label="Return"
            value={formatPct(assumption?.return_pct)}
          />
          <ConfigLine
            label="Inflation"
            value={formatPct(assumption?.inflation_pct)}
          />
          <ConfigLine
            label="ETH growth"
            value={formatPct(assumption?.eth_growth_pct)}
          />
          <ConfigLine
            label="Staking yield"
            value={formatPct(assumption?.staking_yield_pct)}
          />
          <ConfigLine
            label="Planned spend"
            value={
              spendPlan ? `${formatUsd(spendPlan.annual_target)} / yr` : '—'
            }
          />
          <ConfigLine
            label="Initial rate"
            value={
              spendPlan?.initial_rate != null
                ? formatRate(spendPlan.initial_rate)
                : '—'
            }
          />
          <ConfigLine
            label="Guardrail band"
            value={spendPlan ? `±${formatRate(spendPlan.guardrail_band)}` : '—'}
          />
          <ConfigLine
            label="Drawdown start"
            value={spendPlan?.drawdown_start ?? '—'}
          />
          <ConfigLine
            label="Anchor"
            value={spendPlan ? anchorModeLabel(spendPlan.anchor_mode) : '—'}
          />
          <ConfigLine
            label="Floor"
            value={
              spendPlan
                ? spendPlan.floor_annual != null
                  ? `${formatUsd(spendPlan.floor_annual)} / yr`
                  : 'mandatory envelopes'
                : '—'
            }
          />
          <ConfigLine
            label="Bridge thresholds"
            value={spendPlan ? bridgeThresholdsCopy(spendPlan) : '—'}
          />
        </div>
      )}
    </Card>
  )
}

function MortgageCard({
  mortgage,
  accounts,
  onSave,
}: {
  mortgage: Mortgage | null
  accounts: Account[]
  onSave: (input: MortgageInput) => Promise<void>
}) {
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [values, setValues] = useState(() =>
    mortgageFormValues(mortgage, accounts),
  )

  const startEditing = () => {
    setValues(mortgageFormValues(mortgage, accounts))
    setEditing(true)
  }

  const save = async () => {
    setSaving(true)
    try {
      const input = mortgageEdit(values, mortgage, todayIso())
      if (input) {
        await onSave(input)
      }
      setEditing(false)
    } finally {
      setSaving(false)
    }
  }

  const set = (key: keyof typeof values) => (value: string) =>
    setValues((current) => ({ ...current, [key]: value }))

  const linked = accounts.find(
    (account) => account.id === mortgage?.account_id,
  )

  return (
    <Card
      title="Mortgage"
      testId="mortgage-card"
      action={
        editing ? (
          <SaveButton disabled={saving} onClick={() => void save()} />
        ) : (
          <EditButton onClick={startEditing} />
        )
      }
    >
      {editing ? (
        <div className="mt-3 grid grid-cols-1 gap-[11px] sm:grid-cols-2">
          <SelectField
            id="mortgage-account"
            label="Account"
            value={values.accountId}
            options={mortgageAccounts(accounts).map((account) => ({
              value: String(account.id),
              label: `${account.emoji ?? ''} ${account.name}`.trim(),
            }))}
            onChange={set('accountId')}
          />
          <EditField
            id="mortgage-rate"
            label="Rate %"
            value={values.ratePct}
            onChange={set('ratePct')}
          />
          <EditField
            id="mortgage-pi"
            label="P&I $ / mo"
            value={values.monthlyPi}
            onChange={set('monthlyPi')}
          />
          <EditField
            id="mortgage-extra"
            label="Extra principal $ / mo"
            value={values.monthlyExtra}
            onChange={set('monthlyExtra')}
          />
          <EditField
            id="mortgage-escrow"
            label="Escrow $ / mo"
            value={values.monthlyEscrow}
            onChange={set('monthlyEscrow')}
          />
        </div>
      ) : (
        <div className="mt-3">
          <ConfigLine
            label="Account"
            value={
              linked ? `${linked.emoji ?? ''} ${linked.name}`.trim() : '—'
            }
          />
          <ConfigLine
            label="Rate"
            value={mortgage ? formatMortgageRate(mortgage.annual_rate) : '—'}
          />
          <ConfigLine
            label="P&I"
            value={mortgage ? `${formatUsd(mortgage.monthly_pi)} / mo` : '—'}
          />
          <ConfigLine
            label="Extra principal"
            value={mortgage ? `${formatUsd(mortgage.monthly_extra)} / mo` : '—'}
          />
          <ConfigLine
            label="Escrow"
            value={
              mortgage ? `${formatUsd(mortgage.monthly_escrow)} / mo` : '—'
            }
          />
        </div>
      )}
    </Card>
  )
}

interface BandDraftRow {
  start: string
  end: string
  amount: string
  note: string
}

const bandDraftRows = (bands: SpendBand[]): BandDraftRow[] =>
  bands.map((band) => ({
    start: String(band.start_year),
    end: band.end_year == null ? '' : String(band.end_year),
    amount: String(band.annual_amount),
    note: band.note ?? '',
  }))

// The draft parsed back into band inputs — null while any row is
// unparseable (a blank start year, a non-numeric amount), which
// disables Save the way an incomplete config form does.
const bandDraftInputs = (rows: BandDraftRow[]): SpendBandInput[] | null => {
  const bands: SpendBandInput[] = []
  for (const row of rows) {
    const start = row.start.trim() === '' ? undefined : Number(row.start)
    const end = row.end.trim() === '' ? null : Number(row.end)
    const amount = Number(row.amount.replace(/,/g, ''))
    if (
      start == null ||
      !Number.isInteger(start) ||
      (end != null && !Number.isInteger(end)) ||
      !Number.isFinite(amount) ||
      amount < 0
    ) {
      return null
    }
    bands.push({
      start_year: start,
      end_year: end,
      annual_amount: amount,
      note: row.note.trim() === '' ? null : row.note,
    })
  }
  return bands
}

function SpendScheduleCard({
  spendBands,
  annualTarget,
  onSave,
}: {
  spendBands: SpendBand[]
  annualTarget: number | null
  onSave: (input: SpendScheduleInput) => Promise<void>
}) {
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [rows, setRows] = useState<BandDraftRow[]>(() => bandDraftRows(spendBands))

  const startEditing = () => {
    setRows(bandDraftRows(spendBands))
    setEditing(true)
  }

  const draft = bandDraftInputs(rows)
  const problem = draft == null ? null : bandProblem(draft)

  const save = async () => {
    if (draft == null || problem != null) {
      return
    }
    setSaving(true)
    try {
      // An unchanged schedule posts nothing — the config-card rule.
      if (scheduleChanged(draft, spendBands)) {
        await onSave({ effective_date: todayIso(), bands: draft })
      }
      setEditing(false)
    } finally {
      setSaving(false)
    }
  }

  const setRow = (index: number, key: keyof BandDraftRow) => (value: string) =>
    setRows((current) =>
      current.map((row, i) => (i === index ? { ...row, [key]: value } : row)),
    )

  const addRow = () => {
    const start = new Date().getFullYear() + 1
    setRows((current) => [
      ...current,
      {
        start: String(start),
        end: String(start + 9),
        amount: String(annualTarget ?? 0),
        note: '',
      },
    ])
  }

  const removeRow = (index: number) =>
    setRows((current) => current.filter((_, i) => i !== index))

  const yearInput = (testId: string, value: string, onChange: (value: string) => void) => (
    <input
      data-testid={testId}
      type="number"
      placeholder="open"
      value={value}
      onChange={(event) => onChange(event.target.value)}
      className="num w-[84px] rounded-input border border-input-border bg-card px-2 py-2 text-sm"
    />
  )

  return (
    <Card
      title="Spend schedule"
      testId="spend-bands-card"
      action={
        editing ? (
          <div className="flex items-center gap-2">
            <GhostButton label="Cancel" onClick={() => setEditing(false)} />
            <SaveButton
              disabled={saving || draft == null || problem != null}
              onClick={() => void save()}
            />
          </div>
        ) : (
          <EditButton onClick={startEditing} />
        )
      }
    >
      {editing ? (
        <div className="mt-3">
          {rows.map((row, index) => (
            // Rows have no identity beyond their position, like the
            // Forecast view's band rows.
            // eslint-disable-next-line react/no-array-index-key
            <div key={index} className="mt-2 border-b border-hairline-2 pb-2">
              <div className="flex items-center gap-2">
                {yearInput(`settings-band-start-${index}`, row.start, setRow(index, 'start'))}
                <span className="text-xs text-muted-2">→</span>
                {yearInput(`settings-band-end-${index}`, row.end, setRow(index, 'end'))}
                <input
                  data-testid={`settings-band-amount-${index}`}
                  value={row.amount}
                  onChange={(event) => setRow(index, 'amount')(event.target.value)}
                  className="num min-w-0 flex-1 rounded-input border border-input-border bg-card px-2 py-2 text-sm"
                />
                <button
                  type="button"
                  aria-label="Remove band"
                  onClick={() => removeRow(index)}
                  className="px-1 text-[13px] text-muted-2"
                >
                  ✕
                </button>
              </div>
              <input
                data-testid={`settings-band-note-${index}`}
                value={row.note}
                placeholder="Why this band?"
                onChange={(event) => setRow(index, 'note')(event.target.value)}
                className="mt-2 w-full rounded-input border border-input-border bg-card px-2 py-1.5 text-[12px]"
              />
            </div>
          ))}
          {problem != null && (
            <p
              data-testid="settings-band-problem"
              className="mt-2 text-[11.5px] font-semibold text-red-text"
            >
              {problem}
            </p>
          )}
          <button
            type="button"
            onClick={addRow}
            className="mt-2.5 rounded-[8px] border border-input-border px-2 py-1 text-[12px] font-semibold"
          >
            + Add band
          </button>
        </div>
      ) : spendBands.length === 0 ? (
        <p className="mt-3 text-[12.5px] text-muted">
          No bands — spending follows the plan's annual target in every
          simulated year.
        </p>
      ) : (
        <div className="mt-3">
          {spendBands.map((band) => (
            <div
              key={band.id}
              className="flex items-center justify-between border-b border-hairline-2 py-[7px]"
            >
              <div>
                <p className="num text-[13px]">{bandLabel(band)}</p>
                {band.note != null && (
                  <p className="text-[11px] text-muted-2">{band.note}</p>
                )}
              </div>
              <p className="num text-[13px] font-bold">
                {`${formatUsd(band.annual_amount)} / yr`}
              </p>
            </div>
          ))}
        </div>
      )}
    </Card>
  )
}

function SocialSecurityCard({
  socialSecurity,
  onSave,
}: {
  socialSecurity: SocialSecurityEntry[]
  onSave: (inputs: SocialSecurityInput[]) => Promise<void>
}) {
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [values, setValues] = useState(() =>
    socialSecurityFormValues(socialSecurity),
  )

  const startEditing = () => {
    setValues(socialSecurityFormValues(socialSecurity))
    setEditing(true)
  }

  const save = async () => {
    setSaving(true)
    try {
      await onSave(socialSecurityEdits(values, socialSecurity, todayIso()))
      setEditing(false)
    } finally {
      setSaving(false)
    }
  }

  const set = (key: keyof typeof values) => (value: string) =>
    setValues((current) => ({ ...current, [key]: value }))

  return (
    <Card
      title="Social Security"
      testId="social-security-card"
      action={
        editing ? (
          <SaveButton disabled={saving} onClick={() => void save()} />
        ) : (
          <EditButton onClick={startEditing} />
        )
      }
    >
      {editing ? (
        <div className="mt-3 grid grid-cols-1 gap-[11px] sm:grid-cols-3">
          <EditField
            id="ss-you"
            label="You $ / mo"
            value={values.you}
            onChange={set('you')}
          />
          <EditField
            id="ss-spouse"
            label="Spouse $ / mo"
            value={values.spouse}
            onChange={set('spouse')}
          />
          <EditField
            id="ss-start-age"
            label="Start age"
            value={values.startAge}
            onChange={set('startAge')}
          />
        </div>
      ) : (
        <div className="mt-3">
          {socialSecurity.length === 0 && (
            <p className="text-[12.5px] leading-8 text-muted-2">
              no estimates yet
            </p>
          )}
          {socialSecurity.map((entry) => (
            <ConfigLine
              key={entry.person}
              label={`${entry.person === 'you' ? 'You' : 'Spouse'} — from ${entry.start_age}`}
              value={`${formatUsd(entry.monthly_amount)}/mo`}
            />
          ))}
        </div>
      )}
    </Card>
  )
}

function TaxCard({
  taxParam,
  onRevise,
  onAdd,
}: {
  taxParam: TaxParam | null
  onRevise: (taxYear: number, body: TaxParamBody) => Promise<void>
  onAdd: (input: TaxParamInput) => Promise<void>
}) {
  const [mode, setMode] = useState<'view' | 'revise' | 'add'>('view')
  const [saving, setSaving] = useState(false)
  const [values, setValues] = useState(() => taxFormValues(taxParam))

  const addYear = taxParam ? taxParam.tax_year + 1 : new Date().getFullYear()

  const start = (nextMode: 'revise' | 'add') => {
    setValues(taxFormValues(taxParam))
    setMode(nextMode)
  }

  const save = async () => {
    const body = taxParamBody(values)
    if (!body) {
      return
    }
    setSaving(true)
    try {
      if (mode === 'revise' && taxParam) {
        await onRevise(taxParam.tax_year, body)
      } else {
        await onAdd({ tax_year: addYear, ...body })
      }
      setMode('view')
    } finally {
      setSaving(false)
    }
  }

  const set =
    (key: Exclude<keyof TaxFormValues, 'brackets' | 'stateBrackets' | 'stateTreatment'>) =>
    (value: string) =>
      setValues((current) => ({ ...current, [key]: value }))

  const setStateTreatment = (value: string) =>
    setValues((current) => ({
      ...current,
      stateTreatment: value === 'NONE' ? 'NONE' : 'CA_ordinary',
    }))

  type BracketTable = 'brackets' | 'stateBrackets'

  const setBracket = (
    table: BracketTable,
    index: number,
    key: 'rate' | 'upto',
    value: string,
  ) =>
    setValues((current) => ({
      ...current,
      [table]: current[table].map((row, i) =>
        i === index ? { ...row, [key]: value } : row,
      ),
    }))

  const addBracket = (table: BracketTable) =>
    setValues((current) => ({
      ...current,
      [table]: [...current[table], EMPTY_BRACKET],
    }))

  const bracketRows = (
    table: BracketTable,
    idPrefix: string,
    label: string,
    addLabel: string,
  ) => (
    <>
      {values[table].length > 0 && (
        <p className="mt-3 text-[11.5px] text-muted-2">
          {label} · blank up-to = top bracket
        </p>
      )}
      {values[table].map((row, index) => (
        <div
          // Rows are positional form state; there is no stable id.
          // eslint-disable-next-line react/no-array-index-key
          key={index}
          className="mt-[7px] grid grid-cols-1 gap-[11px] sm:grid-cols-2"
        >
          <EditField
            id={`${idPrefix}-rate-${index}`}
            label={`${label === 'Ordinary brackets' ? 'Bracket' : 'State bracket'} ${index + 1} rate %`}
            value={row.rate}
            onChange={(value) => setBracket(table, index, 'rate', value)}
          />
          <EditField
            id={`${idPrefix}-upto-${index}`}
            label={`${label === 'Ordinary brackets' ? 'Bracket' : 'State bracket'} ${index + 1} up to $`}
            value={row.upto}
            onChange={(value) => setBracket(table, index, 'upto', value)}
          />
        </div>
      ))}
      <div className="mt-2">
        <GhostButton label={addLabel} onClick={() => addBracket(table)} />
      </div>
    </>
  )

  return (
    <Card
      title="Tax parameters"
      hint={taxParam ? `${taxParam.tax_year} · ${taxParam.filing_status}` : undefined}
      testId="tax-card"
      action={
        mode === 'view' ? (
          <div className="flex gap-2">
            {taxParam && <EditButton onClick={() => start('revise')} />}
            <GhostButton
              label={`+ Add ${addYear}`}
              onClick={() => start('add')}
            />
          </div>
        ) : (
          <SaveButton disabled={saving} onClick={() => void save()} />
        )
      }
    >
      {mode !== 'view' && (
        <div className="mt-3">
          <div className="grid grid-cols-1 gap-[11px] sm:grid-cols-2">
            <EditField
              id="tax-filing"
              label="Filing status"
              value={values.filingStatus}
              onChange={set('filingStatus')}
            />
            <SelectField
              id="tax-state"
              label="State treatment"
              value={values.stateTreatment}
              options={[
                { value: 'CA_ordinary', label: 'CA · gains as ordinary' },
                { value: 'NONE', label: 'No state income tax' },
              ]}
              onChange={setStateTreatment}
            />
            <EditField
              id="tax-ltcg0"
              label="0% LTCG up to $"
              value={values.ltcg0}
              onChange={set('ltcg0')}
            />
            <EditField
              id="tax-ltcg15"
              label="15% → 20% at $"
              value={values.ltcg15}
              onChange={set('ltcg15')}
            />
            <EditField
              id="tax-niit-rate"
              label="NIIT rate %"
              value={values.niitRate}
              onChange={set('niitRate')}
            />
            <EditField
              id="tax-niit-threshold"
              label="NIIT over $"
              value={values.niitThreshold}
              onChange={set('niitThreshold')}
            />
            <EditField
              id="tax-std"
              label="Std deduction $"
              value={values.stdDeduction}
              onChange={set('stdDeduction')}
            />
            <EditField
              id="tax-state-std"
              label="State std deduction $"
              value={values.stateStdDeduction}
              onChange={set('stateStdDeduction')}
            />
            <EditField
              id="tax-state-credit"
              label="State exemption credit $"
              value={values.stateExemptionCredit}
              onChange={set('stateExemptionCredit')}
            />
          </div>
          {bracketRows('brackets', 'tax-bracket', 'Ordinary brackets', '+ Add bracket')}
          {bracketRows(
            'stateBrackets',
            'tax-state-bracket',
            'State brackets',
            '+ Add state bracket',
          )}
        </div>
      )}
      {mode === 'view' && !taxParam && (
        <p className="mt-3 text-[12.5px] leading-8 text-muted-2">
          no tax years loaded yet
        </p>
      )}
      {mode === 'view' && taxParam && (
        <div className="mt-3">
          <ConfigLine
            label="0% LTCG up to"
            value={formatUsd(taxParam.ltcg_0_ceiling)}
          />
          <ConfigLine
            label="15% → 20% at"
            value={
              taxParam.ltcg_15_ceiling != null
                ? formatUsd(taxParam.ltcg_15_ceiling)
                : '—'
            }
          />
          <ConfigLine
            label="NIIT"
            value={
              taxParam.niit_threshold != null
                ? `${formatRate(taxParam.niit_rate)} over ${formatUsd(taxParam.niit_threshold)}`
                : formatRate(taxParam.niit_rate)
            }
          />
          <ConfigLine
            label="Std deduction"
            value={
              taxParam.std_deduction != null
                ? formatUsd(taxParam.std_deduction)
                : '—'
            }
          />
          <ConfigLine
            label="State"
            value={stateTreatmentLabel(taxParam.state_treatment)}
          />
          {taxParam.state_treatment === 'CA_ordinary' && (
            <>
              <ConfigLine
                label="State std deduction"
                value={
                  taxParam.state_std_deduction != null
                    ? formatUsd(taxParam.state_std_deduction)
                    : '—'
                }
              />
              <ConfigLine
                label="State exemption credit"
                value={
                  taxParam.state_exemption_credit != null
                    ? formatUsd(taxParam.state_exemption_credit)
                    : '—'
                }
              />
            </>
          )}
          {taxParam.ordinary_brackets && taxParam.ordinary_brackets.length > 0 ? (
            <div className="mt-2">
              <p className="text-[11.5px] text-muted-2">Ordinary brackets</p>
              {taxParam.ordinary_brackets.map((bracket) => (
                <p
                  key={bracket.rate}
                  className="num text-[12.5px] leading-7 text-muted"
                >
                  {bracketLabel(bracket)}
                </p>
              ))}
            </div>
          ) : (
            // The engines read a missing table as "no tax" — a
            // default that flatters every 401(k) draw — so an
            // incomplete year says so here, where it can be fixed.
            <p className="mt-2 text-[12.5px] leading-7 text-amber-text">
              no ordinary brackets — 401(k) draws and staking income are
              modelled untaxed
            </p>
          )}
          {taxParam.state_treatment === 'CA_ordinary' &&
            (taxParam.state_brackets && taxParam.state_brackets.length > 0 ? (
              <div className="mt-2">
                <p className="text-[11.5px] text-muted-2">State brackets</p>
                {taxParam.state_brackets.map((bracket) => (
                  <p
                    key={bracket.rate}
                    className="num text-[12.5px] leading-7 text-muted"
                  >
                    {bracketLabel(bracket)}
                  </p>
                ))}
              </div>
            ) : (
              // The same rule as the federal table: a missing schedule
              // charges nothing, and in a year the federal 0% bracket
              // covers that is the whole tax bill gone missing.
              <p className="mt-2 text-[12.5px] leading-7 text-amber-text">
                no state brackets — state tax is modelled at zero
              </p>
            ))}
        </div>
      )}
    </Card>
  )
}

function Settings() {
  const [data, setData] = useState<SettingsData | null>(null)
  const { refresh } = useNetWorth()

  useEffect(() => {
    void Promise.all([
      fetchAccounts(),
      fetchLedger(),
      fetchCategories(),
      fetchQuickLinks(),
      fetchAssumptions(),
      fetchSpendPlan(),
      fetchSocialSecurity(),
      fetchTaxParams(),
      fetchMortgage(),
      fetchSpendBands(),
    ]).then(
      ([
        accounts,
        ledgerPage,
        categories,
        quickLinks,
        assumption,
        spendPlan,
        socialSecurity,
        taxParams,
        mortgage,
        spendBands,
      ]) =>
        setData({
          accounts,
          ledger: ledgerPage.months,
          categories,
          quickLinks,
          assumption,
          spendPlan,
          socialSecurity,
          taxParams,
          mortgage,
          spendBands,
        }),
    )
  }, [])

  const refetchAccounts = async () => {
    // Account changes move net worth, so the header readout refreshes too.
    const [accounts, ledgerPage] = await Promise.all([
      fetchAccounts(),
      fetchLedger(),
      refresh(),
    ])
    setData((current) =>
      current ? { ...current, accounts, ledger: ledgerPage.months } : current,
    )
  }

  const addAccount = async (input: AccountInput) => {
    await createAccount(input)
    await refetchAccounts()
  }

  const classifyAccount = async (
    accountId: number,
    input: AccountClassificationInput,
  ) => {
    await updateAccount(accountId, input)
    await refetchAccounts()
  }

  const removeAccount = async (accountId: number) => {
    await deactivateAccount(accountId)
    await refetchAccounts()
  }

  // A drop hands back one card's new order; the PUT wants every active
  // account, so merge in the other card's side unchanged — assets first,
  // the way the ledger and the balance form list them. The local reorder
  // keeps the row where it was dropped while the requests run.
  const reorderAccounts = async (liability: boolean, orderedIds: number[]) => {
    const accounts = data?.accounts ?? []
    const others = accounts
      .filter(
        (account) => account.active && account.is_liability !== liability,
      )
      .map((account) => account.id)
    const ids = liability
      ? [...others, ...orderedIds]
      : [...orderedIds, ...others]
    setData((current) =>
      current
        ? { ...current, accounts: applyOrder(current.accounts, ids) }
        : current,
    )
    await updateAccountOrder(ids)
    await refetchAccounts()
  }

  const reorderAssets = (ids: number[]) => reorderAccounts(false, ids)

  const reorderLiabilities = (ids: number[]) => reorderAccounts(true, ids)

  const refetchCategories = async () => {
    const categories = await fetchCategories()
    setData((current) => (current ? { ...current, categories } : current))
  }

  const addEnvelope = async (input: CategoryInput) => {
    await createCategory(input)
    await refetchCategories()
  }

  const saveEnvelope = async (categoryId: number, edit: EnvelopeEdit) => {
    if (edit.update) {
      await updateCategory(categoryId, edit.update)
    }
    if (edit.plan) {
      await updateCategoryPlan(categoryId, edit.plan)
    }
    await refetchCategories()
  }

  const archiveEnvelope = async (categoryId: number) => {
    await archiveCategory(categoryId)
    await refetchCategories()
  }

  // GET /api/categories only lists active envelopes, so the card's new
  // order is already the complete list the PUT wants.
  const reorderEnvelopes = async (ids: number[]) => {
    setData((current) =>
      current
        ? { ...current, categories: applyOrder(current.categories, ids) }
        : current,
    )
    await updateCategoryOrder(ids)
    await refetchCategories()
  }

  const refetchQuickLinks = async () => {
    const quickLinks = await fetchQuickLinks()
    setData((current) => (current ? { ...current, quickLinks } : current))
  }

  const addQuickLink = async (input: QuickLinkInput) => {
    await createQuickLink(input)
    await refetchQuickLinks()
  }

  const saveQuickLink = async (quickLinkId: number, input: QuickLinkInput) => {
    await updateQuickLink(quickLinkId, input)
    await refetchQuickLinks()
  }

  const removeQuickLink = async (quickLinkId: number) => {
    await deleteQuickLink(quickLinkId)
    await refetchQuickLinks()
  }

  // Every quick link renders in the card, so the card's new order is
  // already the complete list the PUT wants.
  const reorderQuickLinks = async (ids: number[]) => {
    setData((current) =>
      current
        ? { ...current, quickLinks: applyOrder(current.quickLinks, ids) }
        : current,
    )
    await updateQuickLinkOrder(ids)
    await refetchQuickLinks()
  }

  const saveAssumptions = async (edit: AssumptionsEdit) => {
    if (edit.assumption) {
      await createAssumption(edit.assumption)
    }
    if (edit.spendPlan) {
      await createSpendPlan(edit.spendPlan)
    }
    const [assumption, spendPlan] = await Promise.all([
      fetchAssumptions(),
      fetchSpendPlan(),
    ])
    setData((current) => (current ? { ...current, assumption, spendPlan } : current))
  }

  const saveMortgage = async (input: MortgageInput) => {
    await createMortgage(input)
    const mortgage = await fetchMortgage()
    setData((current) => (current ? { ...current, mortgage } : current))
  }

  const saveSpendBands = async (input: SpendScheduleInput) => {
    await createSpendBands(input)
    const spendBands = await fetchSpendBands()
    setData((current) => (current ? { ...current, spendBands } : current))
  }

  const saveSocialSecurity = async (inputs: SocialSecurityInput[]) => {
    for (const input of inputs) {
      await createSocialSecurity(input)
    }
    const socialSecurity = await fetchSocialSecurity()
    setData((current) => (current ? { ...current, socialSecurity } : current))
  }

  const refetchTaxParams = async () => {
    const taxParams = await fetchTaxParams()
    setData((current) => (current ? { ...current, taxParams } : current))
  }

  const reviseTaxParam = async (taxYear: number, body: TaxParamBody) => {
    await updateTaxParam(taxYear, body)
    await refetchTaxParams()
  }

  const addTaxParam = async (input: TaxParamInput) => {
    await createTaxParam(input)
    await refetchTaxParams()
  }

  if (!data) {
    return <div data-testid="view-settings" />
  }

  return (
    <div data-testid="view-settings" className="flex max-w-[880px] flex-col gap-5">
      <AccountsCard
        title="Assets"
        testId="assets-card"
        rowTestId="settings-asset-row"
        idPrefix="asset"
        liability={false}
        rows={accountRows(data.accounts, data.ledger, false)}
        onAdd={addAccount}
        onClassify={classifyAccount}
        onDeactivate={removeAccount}
        onReorder={reorderAssets}
      />
      <AccountsCard
        title="Liabilities"
        testId="liabilities-card"
        rowTestId="settings-liability-row"
        idPrefix="liability"
        liability
        rows={accountRows(data.accounts, data.ledger, true)}
        onAdd={addAccount}
        onDeactivate={removeAccount}
        onReorder={reorderLiabilities}
      />
      <EnvelopesCard
        categories={data.categories}
        onAdd={addEnvelope}
        onSave={saveEnvelope}
        onArchive={archiveEnvelope}
        onReorder={reorderEnvelopes}
      />
      <QuickLinksCard
        links={data.quickLinks}
        onAdd={addQuickLink}
        onSave={saveQuickLink}
        onDelete={removeQuickLink}
        onReorder={reorderQuickLinks}
      />
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
        <AssumptionsCard
          assumption={data.assumption}
          spendPlan={data.spendPlan}
          onSave={saveAssumptions}
        />
        <SocialSecurityCard
          socialSecurity={data.socialSecurity}
          onSave={saveSocialSecurity}
        />
        <MortgageCard
          mortgage={data.mortgage}
          accounts={data.accounts}
          onSave={saveMortgage}
        />
        <SpendScheduleCard
          spendBands={data.spendBands}
          annualTarget={data.spendPlan?.annual_target ?? null}
          onSave={saveSpendBands}
        />
      </div>
      <TaxCard
        taxParam={data.taxParams.at(-1) ?? null}
        onRevise={reviseTaxParam}
        onAdd={addTaxParam}
      />
    </div>
  )
}

export default Settings
