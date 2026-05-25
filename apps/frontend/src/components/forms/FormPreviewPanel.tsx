"use client"

/**
 * FormPreviewPanel — live preview of form fields for the admin Form Builder.
 *
 * Converts FieldFormValues[] (from the config form) into FormField[] and
 * renders them using the shared FieldRenderer inside its own FormProvider.
 * No connection to the parent config form — purely for visual preview.
 */

import { useMemo } from "react"
import { useForm, FormProvider } from "react-hook-form"
import { Eye } from "lucide-react"

import type { FormField, FormFieldType } from "@/types"
import { FieldRenderer } from "@/components/forms/FieldRenderer"

const HAS_OPTIONS: FormFieldType[] = ["SINGLE_CHOICE", "MULTI_CHOICE", "DROPDOWN"]

interface FieldFormValues {
  id: string
  type: string
  label: string
  required: boolean
  placeholder?: string
  options?: string
  max_length?: number
  min?: number
  max?: number
  accept?: string
}

interface FormPreviewPanelProps {
  fields: FieldFormValues[]
  docTypeName: string
}

function convertToFormFields(rawFields: FieldFormValues[]): FormField[] {
  return rawFields
    .filter((f) => f.id && f.label)
    .map((f) => ({
      id: f.id,
      type: f.type as FormFieldType,
      label: f.label,
      required: f.required,
      placeholder: f.placeholder || undefined,
      options: HAS_OPTIONS.includes(f.type as FormFieldType)
        ? (f.options ?? "")
            .split("\n")
            .map((o) => o.trim())
            .filter(Boolean)
        : undefined,
      max_length: f.max_length || undefined,
      min: f.min,
      max: f.max,
      accept: f.accept || undefined,
    }))
}

export function FormPreviewPanel({ fields, docTypeName }: FormPreviewPanelProps) {
  const formFields = useMemo(() => convertToFormFields(fields), [fields])

  const methods = useForm({ mode: "onChange" })

  return (
    <div className="rounded-xl border border-surface-container-high bg-surface-container-lowest overflow-hidden h-full w-full flex flex-col">
      {/* Preview header */}
      <div className="flex items-center gap-2 px-4 py-3 border-b border-surface-container-high bg-surface-container-low shrink-0">
        <Eye size={14} className="text-primary" />
        <span className="text-xs font-semibold text-primary uppercase tracking-wider">Preview</span>
        <span className="text-xs text-on-surface-variant font-body ml-1 truncate">— {docTypeName}</span>
      </div>

      {/* Preview body */}
      <div className="flex-1 overflow-y-auto px-5 py-5">
        {formFields.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full min-h-[200px] text-center text-on-surface-variant font-body">
            <Eye size={32} className="mb-3 opacity-30" />
            <p className="text-sm">Chưa có trường nào để xem trước</p>
            <p className="text-xs mt-1 opacity-70">Thêm trường ở bên trái để xem preview</p>
          </div>
        ) : (
          <FormProvider {...methods}>
            <form noValidate className="space-y-5">
              {formFields.map((field) => (
                <FieldRenderer key={field.id} field={field} />
              ))}
            </form>
          </FormProvider>
        )}
      </div>
    </div>
  )
}
