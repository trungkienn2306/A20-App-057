"use client"

import { useEffect, useMemo } from "react"
import { FormProvider, useForm } from "react-hook-form"
import { Button } from "@/components/ui/button"
import { FieldRenderer } from "@/components/forms/FieldRenderer"
import { cn } from "@/lib/cn"
import type { FormField, FormFieldType } from "@/types"
import type { FormAction } from "./useStudentChat"

interface FormWidgetProps {
  formAction: FormAction
  onSubmit: (data: Record<string, unknown>) => void
  onCancel: () => void
  onChangeType?: () => void
  isLoading: boolean
}

interface PropertyDef {
  type?: string | string[]
  format?: string
  enum?: Array<string | number>
  title?: string
}

interface FieldSchemaDef {
  id?: string
  type?: FormFieldType | string
  label?: string
  required?: boolean
  placeholder?: string
  options?: string[]
  max_length?: number
  min?: number
  max?: number
  accept?: string
}

const DEFAULT_FIELD_TYPE: FormFieldType = "SHORT_TEXT"
const OPTION_FIELD_TYPES = new Set<FormFieldType>([
  "SINGLE_CHOICE",
  "MULTI_CHOICE",
  "DROPDOWN",
])

function normalizeFieldType(fieldType: string | undefined): FormFieldType {
  const normalized = String(fieldType ?? "").toUpperCase()

  if (normalized === "PARAGRAPH") return "PARAGRAPH"
  if (normalized === "DATE") return "DATE"
  if (normalized === "NUMBER") return "NUMBER"
  if (normalized === "SCALE") return "SCALE"
  if (normalized === "MULTI_CHOICE") return "MULTI_CHOICE"
  if (normalized === "SINGLE_CHOICE") return "SINGLE_CHOICE"
  if (normalized === "DROPDOWN") return "DROPDOWN"
  if (normalized === "EMAIL") return "EMAIL"
  if (normalized === "FILE_UPLOAD") return "FILE_UPLOAD"

  return DEFAULT_FIELD_TYPE
}

function baseJsonType(def: PropertyDef): string | undefined {
  return Array.isArray(def.type) ? def.type[0] : def.type
}

function mapJsonSchemaType(def: PropertyDef): FormFieldType {
  const baseType = baseJsonType(def)

  if (def.enum && def.enum.length > 0) return "DROPDOWN"
  if (def.format === "date") return "DATE"
  if (def.format === "email") return "EMAIL"
  if (def.format === "longtext" || def.format === "textarea") return "PARAGRAPH"
  if (baseType === "number" || baseType === "integer") return "NUMBER"
  if (baseType === "boolean") return "SINGLE_CHOICE"

  return DEFAULT_FIELD_TYPE
}

function parseFormFields(formAction: FormAction): FormField[] {
  const schema = formAction.form_schema as {
    properties?: Record<string, PropertyDef>
    required?: string[]
    fields?: FieldSchemaDef[]
  }

  const fieldEntries = Array.isArray(schema.fields) ? schema.fields : []
  if (fieldEntries.length > 0) {
    return fieldEntries
      .filter((field) => typeof field.id === "string" && field.id.trim().length > 0)
      .map((field) => {
        const type = normalizeFieldType(field.type)
        return {
          id: String(field.id),
          type,
          label: field.label ?? String(field.id),
          required: Boolean(field.required),
          placeholder: field.placeholder,
          options: OPTION_FIELD_TYPES.has(type) ? field.options ?? [] : undefined,
          max_length: field.max_length,
          min: field.min,
          max: field.max,
          accept: field.accept,
        }
      })
  }

  const properties = schema.properties ?? {}
  const required = new Set(schema.required ?? [])

  return Object.entries(properties).map(([name, def]) => {
    const type = mapJsonSchemaType(def)
    return {
      id: name,
      type,
      label: def.title ?? name,
      required: required.has(name),
      options:
        type === "SINGLE_CHOICE" && baseJsonType(def) === "boolean"
          ? ["true", "false"]
          : OPTION_FIELD_TYPES.has(type)
            ? def.enum?.map((option) => String(option)) ?? []
            : undefined,
    }
  })
}

function buildDefaultValues(fields: FormField[]): Record<string, unknown> {
  return fields.reduce<Record<string, unknown>>((acc, field) => {
    if (field.type === "MULTI_CHOICE") {
      return { ...acc, [field.id]: [] }
    }
    if (field.type === "SCALE") {
      return { ...acc, [field.id]: field.min ?? 1 }
    }
    return { ...acc, [field.id]: "" }
  }, {})
}

function isEmptyValue(value: unknown): boolean {
  if (Array.isArray(value)) return value.length === 0
  if (typeof value === "string") return value.trim().length === 0
  return value === null || value === undefined
}

export function FormWidget({
  formAction,
  onSubmit,
  onCancel,
  onChangeType,
  isLoading,
}: FormWidgetProps) {
  const fields = useMemo(() => parseFormFields(formAction), [formAction])
  const defaultValues = useMemo(() => buildDefaultValues(fields), [fields])
  const methods = useForm<Record<string, unknown>>({ defaultValues })

  useEffect(() => {
    methods.reset(defaultValues)
  }, [defaultValues, methods])

  const requiredFields = fields.filter((field) => field.required)
  const requiredCount = requiredFields.length
  const totalCount = fields.length
  const currentValues = methods.watch()
  const missingRequiredFields =
    methods.formState.submitCount > 0
      ? requiredFields.filter((field) => isEmptyValue(currentValues[field.id]))
      : []

  return (
    <FormProvider {...methods}>
      <form
        onSubmit={methods.handleSubmit(onSubmit)}
        className="mt-3 space-y-4 rounded-[1.25rem] bg-surface-container-lowest/92 p-4 shadow-[0_18px_48px_-42px_rgba(0,54,105,0.58)] ring-1 ring-white/90"
        aria-label={formAction.doc_type_name}
        noValidate
      >
        <div className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-start">
          <div className="space-y-2">
            <p className="text-[11px] font-semibold tracking-[0.22em] text-primary/70">
              đang điền biểu mẫu
            </p>
            <h3 className="font-headline text-lg font-black tracking-[-0.03em] text-on-surface">
              {formAction.doc_type_name}
            </h3>
          </div>
          <dl className="grid grid-cols-2 gap-2 text-xs sm:min-w-44">
            <div className="rounded-xl bg-surface-container px-3 py-2">
              <dt className="text-on-surface-variant">Bắt buộc</dt>
              <dd className="mt-1 font-semibold text-on-surface">{requiredCount}/{totalCount}</dd>
            </div>
            <div className="rounded-xl bg-primary/10 px-3 py-2">
              <dt className="text-primary/75">Thời gian xử lý</dt>
              <dd className="mt-1 font-semibold text-primary">
                {typeof formAction.sla_hours === "number" ? `${formAction.sla_hours} giờ` : "—"}
              </dd>
            </div>
          </dl>
        </div>

        {missingRequiredFields.length > 0 ? (
          <div className="rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-900 ring-1 ring-amber-200/80">
            <p className="font-semibold">Vui lòng bổ sung các trường bắt buộc:</p>
            <ul className="mt-1 list-disc pl-4 leading-5">
              {missingRequiredFields.map((field) => (
                <li key={field.id}>{field.label}</li>
              ))}
            </ul>
          </div>
        ) : null}

        <fieldset disabled={isLoading} className="space-y-3 disabled:opacity-70">
          {fields.length === 0 ? (
            <p className="rounded-xl bg-surface-container px-3 py-3 text-xs leading-5 text-on-surface-variant">
              Biểu mẫu này không yêu cầu thông tin bổ sung.
            </p>
          ) : null}

          {fields.map((field) => (
            <FieldRenderer key={field.id} field={field} />
          ))}
        </fieldset>

        <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
          {onChangeType ? (
            <Button type="button" variant="outline" onClick={onChangeType} disabled={isLoading}>
              Chọn loại đơn khác
            </Button>
          ) : null}
          <Button type="button" variant="outline" onClick={onCancel} disabled={isLoading}>
            Hủy
          </Button>
          <Button type="submit" disabled={isLoading}>
            {isLoading ? (
              <span
                className={cn(
                  "mr-2 inline-block h-3 w-3 animate-spin rounded-full",
                  "border-2 border-white/40 border-t-white",
                )}
                aria-hidden
              />
            ) : null}
            {isLoading ? "Đang nộp..." : "Nộp đơn"}
          </Button>
        </div>
      </form>
    </FormProvider>
  )
}
