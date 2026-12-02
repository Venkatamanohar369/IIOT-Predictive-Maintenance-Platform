import type { ButtonHTMLAttributes, HTMLAttributes, SelectHTMLAttributes } from "react";
import { cn } from "../../lib/utils";

export function Panel({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("panel-3d rounded-md", className)} {...props} />;
}

export function PanelHeader({
  className,
  ...props
}: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "flex items-center justify-between gap-2 rounded-t-md border-b border-[#263142] bg-[#121822] px-4 py-3",
        className
      )}
      {...props}
    />
  );
}

export function PanelBody({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-4", className)} {...props} />;
}

export type BadgeTone = "neutral" | "accent" | "healthy" | "warning" | "critical";

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: "border-[#263142] bg-[#161D28] text-[#CBD5E1]",
  accent: "border-[#06B6D4]/45 bg-[#06B6D4]/12 text-[#22D3EE]",
  healthy: "border-[#10B981]/40 bg-[#10B981]/12 text-[#34D399]",
  warning: "border-[#F59E0B]/45 bg-[#F59E0B]/14 text-[#FBBF24]",
  critical: "border-[#EF4444]/50 bg-[#EF4444]/16 text-[#FCA5A5]",
};

export function StatusBadge({
  tone = "neutral",
  className,
  ...props
}: HTMLAttributes<HTMLSpanElement> & { tone?: BadgeTone }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-xs font-medium shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]",
        TONE_CLASSES[tone],
        className
      )}
      {...props}
    />
  );
}

export type ButtonVariant = "primary" | "secondary" | "danger" | "ghost";

const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  primary:
    "btn-3d border border-[#06B6D4]/60 bg-[#06B6D4] text-[#07090D] font-semibold hover:bg-[#22D3EE]",
  secondary:
    "btn-3d border border-[#334155] bg-[#161D28] text-[#F8FAFC] hover:border-[#475569] hover:bg-[#1E293B]",
  danger:
    "btn-3d border border-[#EF4444]/60 bg-[#EF4444]/20 text-[#FECACA] hover:bg-[#EF4444]/30",
  ghost:
    "border border-transparent bg-transparent text-[#CBD5E1] hover:bg-[#161D28] hover:text-[#F8FAFC]",
};

export function Button({
  variant = "secondary",
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant }) {
  return (
    <button
      className={cn(
        "inline-flex min-h-8 cursor-pointer items-center justify-center gap-2 rounded px-3 py-1.5 text-xs font-medium transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#06B6D4] disabled:cursor-not-allowed disabled:opacity-50",
        BUTTON_VARIANTS[variant],
        className
      )}
      {...props}
    />
  );
}

export function SelectControl({
  className,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={cn(
        "well-3d min-h-9 w-full rounded px-2.5 py-1.5 text-xs text-[#F8FAFC] focus:border-[#06B6D4] focus:outline-none",
        className
      )}
      {...props}
    />
  );
}

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn("animate-pulse rounded bg-[#161D28]", className)}
      aria-hidden="true"
    />
  );
}
