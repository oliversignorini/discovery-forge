import type { ReactNode } from 'react'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

/** Sentinel for "unset" in a Select — Base UI select items can't carry an empty string value. */
export const UNSET = '__unset__'

interface FieldProps {
  label: string
  htmlFor?: string
  error?: string
  children: ReactNode
  required?: boolean
}

export function Field({ label, htmlFor, error, children, required }: FieldProps) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={htmlFor}>
        {label}
        {required && <span className="text-destructive"> *</span>}
      </Label>
      {children}
      {error && <p className="text-sm text-destructive">{error}</p>}
    </div>
  )
}

const SCALE_OPTIONS = [1, 2, 3, 4, 5] as const

/** A 1–5 IntegerChoices select that can also be left unset (null). */
export function ScaleSelect({
  value,
  onChange,
  placeholder = 'Not set',
}: {
  value: number | null
  onChange: (value: number | null) => void
  placeholder?: string
}) {
  return (
    <Select
      value={value === null ? UNSET : String(value)}
      onValueChange={(v) => onChange(v === UNSET ? null : Number(v))}
    >
      <SelectTrigger className="w-full">
        {/* Select.Value renders the raw value string unless told how to format it —
            without this it would literally show "__unset__" or "3" instead of a label. */}
        <SelectValue>{(v: string) => (v === UNSET ? placeholder : v)}</SelectValue>
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={UNSET}>{placeholder}</SelectItem>
        {SCALE_OPTIONS.map((n) => (
          <SelectItem key={n} value={String(n)}>
            {n}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

/** A required select over a fixed list of {value, label} choices — enums from the schema. */
export function ChoiceSelect<T extends string>({
  value,
  onChange,
  options,
  placeholder,
}: {
  value: T
  onChange: (value: T) => void
  options: readonly { value: T; label: string }[]
  placeholder?: string
}) {
  return (
    <Select value={value} onValueChange={(v) => onChange(v as T)}>
      <SelectTrigger className="w-full">
        <SelectValue>
          {(v: T) => options.find((opt) => opt.value === v)?.label ?? placeholder}
        </SelectValue>
      </SelectTrigger>
      <SelectContent>
        {options.map((opt) => (
          <SelectItem key={opt.value} value={opt.value}>
            {opt.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

/** An optional select over {value, label} choices, plus an "unset" option. */
export function OptionalSelect({
  value,
  onChange,
  options,
  placeholder = 'None',
}: {
  value: number | null
  onChange: (value: number | null) => void
  options: readonly { value: number; label: string }[]
  placeholder?: string
}) {
  return (
    <Select
      value={value === null ? UNSET : String(value)}
      onValueChange={(v) => onChange(v === UNSET ? null : Number(v))}
    >
      <SelectTrigger className="w-full">
        <SelectValue>
          {(v: string) =>
            v === UNSET ? placeholder : (options.find((opt) => String(opt.value) === v)?.label ?? v)
          }
        </SelectValue>
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={UNSET}>{placeholder}</SelectItem>
        {options.map((opt) => (
          <SelectItem key={opt.value} value={String(opt.value)}>
            {opt.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
