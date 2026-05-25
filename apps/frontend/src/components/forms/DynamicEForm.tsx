"use client"

import { useForm, FormProvider, useWatch } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import { Loader2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { ConditionalFieldRenderer } from "./ConditionalFieldRenderer"
import { buildZodSchema, validateConditional } from "@/shared/form-validation"
import type { FieldDefinition } from "@/shared/form-validation"

interface DynamicEFormProps {
  fields: FieldDefinition[]
  onSubmit: (data: Record<string, unknown>) => void
  isSubmitting?: boolean
  submitLabel?: string
}

function FormFields({ fields }: { fields: FieldDefinition[] }) {
  const formValues = useWatch()

  return (
    <div className="space-y-5">
      {fields.map((field) => {
        if (field.visibleWhen) {
          const visible = validateConditional(
            field.visibleWhen,
            formValues as Record<string, unknown>,
          )
          if (!visible) return null
        }
        return <ConditionalFieldRenderer key={field.key} field={field} />
      })}
    </div>
  )
}

export function DynamicEForm({
  fields,
  onSubmit,
  isSubmitting = false,
  submitLabel = "Nộp đơn",
}: DynamicEFormProps) {
  const schema = buildZodSchema(fields)
  const methods = useForm({
    resolver: zodResolver(schema),
    mode: "onSubmit",
  })

  const handleSubmit = methods.handleSubmit((data) => {
    onSubmit(data as Record<string, unknown>)
  })

  return (
    <FormProvider {...methods}>
      <form onSubmit={handleSubmit} className="space-y-6" noValidate>
        <FormFields fields={fields} />

        <Button type="submit" className="w-full" disabled={isSubmitting}>
          {isSubmitting ? (
            <>
              <Loader2 size={16} className="animate-spin mr-2" />
              Đang nộp…
            </>
          ) : (
            submitLabel
          )}
        </Button>
      </form>
    </FormProvider>
  )
}
