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
        "flex items-center justify-between gap-2 rounded-t-md border-b border-[#BBDDEA] bg-gradient-to-r from-[#DDF1F8] to-[#EAF8FC] px-4 py-3",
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
  neutral: "border-[#BBDDEA] bg-white text-[#1F4E82]",
  accent: "border-[#06B6D4]/60 bg-[#06B6D4]/12 text-[#0E7490]",
  healthy: "border-[#10B981]/40 bg-[#10B981]/12 text-[#047857]",
  warning: "border-[#F59E0B]/45 bg-[#F59E0B]/14 text-[#B45309]",
  critical: "border-[#EF4444]/50 bg-[#EF4444]/16 text-[#B91C1C]",
};

export function StatusBadge({
  tone = "neutral",
  className,
  ...props
}: HTMLAttributes<HTMLSpanElement> & { tone?: BadgeTone }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-xs font-medium shadow-[inset_0_1px_0_rgba(255,255,255,0.6)]",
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
    "btn-3d border border-[#0891B2] bg-[#06B6D4] text-[#06284F] font-semibold hover:bg-[#22D3EE]",
  secondary:
    "btn-3d border border-[#9CCBDD] bg-white text-[#0A3566] hover:border-[#06B6D4] hover:bg-[#E6F7FC]",
  danger:
    "btn-3d border border-[#EF4444]/60 bg-[#FEE2E2] text-[#991B1B] hover:bg-[#FECACA]",
  ghost:
    "border border-transparent bg-transparent text-[#1F4E82] hover:bg-[#E6F7FC] hover:text-[#0A3566]",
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
        "well-3d min-h-9 w-full rounded px-2.5 py-1.5 text-xs text-[#0A3566] focus:border-[#06B6D4] focus:outline-none",
        className
      )}
      {...props}
    />
  );
}

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn("animate-pulse rounded bg-[#D3EBF4]", className)}
      aria-hidden="true"
    />
  );
}
