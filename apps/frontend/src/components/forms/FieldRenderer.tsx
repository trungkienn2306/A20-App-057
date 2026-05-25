"use client"

import { Controller, useFormContext, type RegisterOptions } from "react-hook-form"

import type { FormField } from "@/types"
import { cn } from "@/lib/cn"

import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"

const REQUIRED_MESSAGE = "Trường này là bắt buộc"

function textRules(field: FormField): RegisterOptions {
  return {
    required: field.required ? REQUIRED_MESSAGE : false,
    maxLength: field.max_length
      ? {
          value: field.max_length,
          message: `Tối đa ${field.max_length} ký tự`,
        }
      : undefined,
  }
}

function numberRules(field: FormField): RegisterOptions {
  return {
    required: field.required ? REQUIRED_MESSAGE : false,
    min:
      field.min !== undefined
        ? { value: field.min, message: `Giá trị tối thiểu là ${field.min}` }
        : undefined,
    max:
      field.max !== undefined
        ? { value: field.max, message: `Giá trị tối đa là ${field.max}` }
        : undefined,
    setValueAs: (value) => (value === "" ? undefined : Number(value)),
  }
}

function emailRules(field: FormField): RegisterOptions {
  return {
    required: field.required ? REQUIRED_MESSAGE : false,
    maxLength: field.max_length
      ? {
          value: field.max_length,
          message: `Tối đa ${field.max_length} ký tự`,
        }
      : undefined,
    pattern: {
      value: /^[^\s@]+@[^\s@]+\.[^\s@]+$/,
      message: "Email không hợp lệ",
    },
  }
}

function requiredArrayRule(required: boolean) {
  return {
    validate: (value: unknown) => {
      if (!required) return true
      return Array.isArray(value) && value.length > 0 ? true : REQUIRED_MESSAGE
    },
  }
}

export function FieldRenderer({ field }: { field: FormField }) {
  const {
    register,
    control,
    formState: { errors },
  } = useFormContext()
  const error = errors[field.id]?.message as string | undefined

  const isChoice = field.type === "MULTI_CHOICE" || field.type === "SINGLE_CHOICE"

  return (
    <div className="space-y-1.5">
      {isChoice ? (
        <p
          className={cn(
            "text-sm font-body font-medium",
            error ? "text-error" : "text-on-surface",
          )}
        >
          {field.label}
          {field.required && <span className="text-error ml-1">*</span>}
        </p>
      ) : (
        <Label
          htmlFor={field.id}
          className={cn(
            "text-sm font-body",
            error ? "text-error" : "text-on-surface-variant",
          )}
        >
          {field.label}
          {field.required && <span className="text-error ml-1">*</span>}
        </Label>
      )}

      {field.type === "SHORT_TEXT" && (
        <Input
          id={field.id}
          type="text"
          placeholder={field.placeholder}
          aria-invalid={!!error}
          {...register(field.id, textRules(field))}
        />
      )}

      {field.type === "PARAGRAPH" && (
        <textarea
          id={field.id}
          placeholder={field.placeholder}
          rows={4}
          aria-invalid={!!error}
          className={cn(
            "w-full rounded-lg px-3 py-2 text-sm font-body resize-none",
            "bg-surface-container text-on-surface placeholder:text-on-surface-variant",
            "border-0 outline-none ring-1",
            error ? "ring-error" : "ring-surface-container-high",
            "focus:ring-primary/40 transition-shadow",
          )}
          {...register(field.id, textRules(field))}
        />
      )}

      {field.type === "NUMBER" && (
        <Input
          id={field.id}
          type="number"
          placeholder={field.placeholder ?? "0"}
          min={field.min}
          max={field.max}
          aria-invalid={!!error}
          {...register(field.id, numberRules(field))}
        />
      )}

      {field.type === "DATE" && (
        <Input
          id={field.id}
          type="date"
          aria-invalid={!!error}
          {...register(field.id, {
            required: field.required ? REQUIRED_MESSAGE : false,
          })}
        />
      )}

      {field.type === "EMAIL" && (
        <Input
          id={field.id}
          type="email"
          placeholder={field.placeholder ?? "email@example.com"}
          aria-invalid={!!error}
          {...register(field.id, emailRules(field))}
        />
      )}

      {field.type === "SINGLE_CHOICE" && (
        <div className="space-y-2">
          {(field.options ?? []).map((opt) => (
            <label key={opt} className="flex items-center gap-2 cursor-pointer">
              <input
                type="radio"
                value={opt}
                className="w-4 h-4 accent-primary"
                {...register(field.id, {
                  required: field.required ? REQUIRED_MESSAGE : false,
                })}
              />
              <span className="text-sm font-body text-on-surface">{opt}</span>
            </label>
          ))}
        </div>
      )}

      {field.type === "MULTI_CHOICE" && (
        <Controller
          name={field.id}
          control={control}
          defaultValue={[]}
          rules={requiredArrayRule(field.required)}
          render={({ field: f }) => (
            <div className="space-y-2">
              {(field.options ?? []).map((opt) => {
                const values = (f.value as string[]) ?? []
                return (
                  <div key={opt} className="flex items-center gap-2">
                    <Checkbox
                      id={`${field.id}-${opt}`}
                      checked={values.includes(opt)}
                      onCheckedChange={(checked) => {
                        f.onChange(
                          checked
                            ? [...values, opt]
                            : values.filter((value) => value !== opt),
                        )
                      }}
                    />
                    <label
                      htmlFor={`${field.id}-${opt}`}
                      className="text-sm font-body text-on-surface cursor-pointer"
                    >
                      {opt}
                    </label>
                  </div>
                )
              })}
            </div>
          )}
        />
      )}

      {field.type === "DROPDOWN" && (
        <Controller
          name={field.id}
          control={control}
          rules={{ required: field.required ? REQUIRED_MESSAGE : false }}
          render={({ field: f }) => (
            <Select value={(f.value as string) ?? ""} onValueChange={f.onChange}>
              <SelectTrigger id={field.id} aria-invalid={!!error}>
                <SelectValue placeholder="-- Chọn --" />
              </SelectTrigger>
              <SelectContent>
                {(field.options ?? []).map((opt) => (
                  <SelectItem key={opt} value={opt}>
                    {opt}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
        />
      )}

      {field.type === "SCALE" && (
        <Controller
          name={field.id}
          control={control}
          defaultValue={field.min ?? 1}
          rules={{
            min:
              field.min !== undefined
                ? { value: field.min, message: `Giá trị tối thiểu là ${field.min}` }
                : undefined,
            max:
              field.max !== undefined
                ? { value: field.max, message: `Giá trị tối đa là ${field.max}` }
                : undefined,
          }}
          render={({ field: f }) => (
            <div className="space-y-2">
              <input
                type="range"
                min={field.min ?? 1}
                max={field.max ?? 10}
                value={(f.value as number) ?? (field.min ?? 1)}
                onChange={(event) => f.onChange(Number(event.target.value))}
                className="w-full accent-primary"
                aria-label={field.label}
              />
              <div className="flex justify-between text-xs text-on-surface-variant font-body">
                <span>{field.min ?? 1}</span>
                <span className="font-semibold text-primary">
                  Giá trị: {(f.value as number) ?? (field.min ?? 1)}
                </span>
                <span>{field.max ?? 10}</span>
              </div>
            </div>
          )}
        />
      )}

      {field.type === "FILE_UPLOAD" && (
        <Controller
          name={field.id}
          control={control}
          rules={{ required: field.required ? REQUIRED_MESSAGE : false }}
          render={({ field: f }) => (
            <div className="space-y-2">
              <input
                id={field.id}
                type="file"
                accept={field.accept}
                multiple={Boolean(field.allow_multiple)}
                aria-invalid={!!error}
                onChange={(e) => {
                  const files = e.target.files
                  if (!files || files.length === 0) {
                    f.onChange(undefined)
                    return
                  }
                  f.onChange(field.allow_multiple ? files : files[0])
                }}
                className="block w-full text-sm font-body text-on-surface-variant file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-sm file:font-semibold file:bg-primary/10 file:text-primary hover:file:bg-primary/20 cursor-pointer"
              />
              {(() => {
                if (typeof File !== "undefined" && f.value instanceof File) {
                  return (
                    <p className="text-xs text-on-surface-variant">
                      Đã chọn: {f.value.name}
                    </p>
                  )
                }
                if (typeof FileList !== "undefined" && f.value instanceof FileList) {
                  return (
                    <p className="text-xs text-on-surface-variant">
                      Đã chọn: {f.value.length} tệp
                    </p>
                  )
                }
                if (typeof f.value === "string" && f.value.trim().length > 0) {
                  return (
                    <p className="text-xs text-on-surface-variant">
                      Đã chọn tệp đính kèm
                    </p>
                  )
                }
                return null
              })()}
            </div>
          )}
        />
      )}

      {error && (
        <p className="text-xs text-error font-body" role="alert">
          {error}
        </p>
      )}
    </div>
  )
}
