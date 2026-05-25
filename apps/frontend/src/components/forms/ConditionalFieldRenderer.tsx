"use client"

import { useFormContext, Controller } from "react-hook-form"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Label } from "@/components/ui/label"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { cn } from "@/lib/utils"
import type { FieldDefinition } from "@/shared/form-validation"

interface ConditionalFieldRendererProps {
  field: FieldDefinition
}

export function ConditionalFieldRenderer({
  field,
}: ConditionalFieldRendererProps) {
  const {
    register,
    control,
    formState: { errors },
  } = useFormContext()
  const error = errors[field.key]?.message as string | undefined

  const renderInput = () => {
    switch (field.type) {
      case "textarea":
        return (
          <Textarea
            id={field.key}
            placeholder={field.placeholder}
            aria-invalid={!!error}
            {...register(field.key)}
          />
        )

      case "select":
        return (
          <Controller
            name={field.key}
            control={control}
            render={({ field: f }) => (
              <select
                id={field.key}
                value={(f.value as string) ?? ""}
                onChange={f.onChange}
                onBlur={f.onBlur}
                ref={f.ref}
                className={cn(
                  "flex h-11 w-full rounded-sm bg-surface-container-high px-4 py-2 text-sm text-on-surface",
                  "border-0 border-b-2 border-transparent focus:border-b-primary",
                  "focus:outline-none transition-colors duration-200",
                  "disabled:cursor-not-allowed disabled:opacity-50",
                )}
                aria-label={field.label}
              >
                <option value="">Chọn…</option>
                {field.options?.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            )}
          />
        )

      case "checkbox":
        return (
          <Controller
            name={field.key}
            control={control}
            render={({ field: f }) => (
              <div className="flex items-center gap-2">
                <Checkbox
                  id={field.key}
                  checked={(f.value as boolean) ?? false}
                  onCheckedChange={f.onChange}
                  aria-label={field.label}
                />
                <label
                  htmlFor={field.key}
                  className="text-sm text-on-surface cursor-pointer"
                >
                  {field.label}
                </label>
              </div>
            )}
          />
        )

      case "number":
        return (
          <Input
            id={field.key}
            type="number"
            placeholder={field.placeholder}
            aria-invalid={!!error}
            {...register(field.key)}
          />
        )

      case "date":
        return (
          <Input
            id={field.key}
            type="date"
            aria-invalid={!!error}
            {...register(field.key)}
          />
        )

      case "email":
        return (
          <Input
            id={field.key}
            type="email"
            placeholder={field.placeholder ?? "email@example.com"}
            aria-invalid={!!error}
            {...register(field.key)}
          />
        )

      default:
        return (
          <Input
            id={field.key}
            type="text"
            placeholder={field.placeholder}
            aria-invalid={!!error}
            {...register(field.key)}
          />
        )
    }
  }

  return (
    <div className="space-y-1.5">
      {field.type !== "checkbox" && (
        <Label
          htmlFor={field.key}
          className={cn(
            "text-sm transition-colors duration-200",
            error ? "text-error" : "text-on-surface-variant",
          )}
        >
          {field.label}
          {field.required && (
            <span className="text-error ml-1" aria-hidden="true">
              *
            </span>
          )}
        </Label>
      )}
      {renderInput()}
      {error && (
        <p className="text-xs text-error" role="alert">
          {error}
        </p>
      )}
    </div>
  )
}
