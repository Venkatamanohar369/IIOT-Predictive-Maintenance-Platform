import type { ButtonHTMLAttributes, HTMLAttributes, SelectHTMLAttributes } from "react";
import { cn } from "../../lib/utils";

export function Panel({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("panel-3d rounded-md", className)}
      {...props}
    />
  );
}

export function PanelHeader({
  className,
  ...props
}: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "flex items-center justify-between gap-2 border-b border-[#262D38] bg-[#131820] px-4 py-3 rounded-t-md",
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
  neutral: "border-[#262D38] bg-[#181D26] text-[#94A3B8]",
  accent: "border-[#06B6D4]/40 bg-[#06B6D4]/10 text-[#22D3EE]",
  healthy: "border-[#10B981]/35 bg-[#10B981]/10 text-[#34D399]",
  warning: "border-[#F59E0B]/40 bg-[#F59E0B]/12 text-[#FBBF24]",
  critical: "border-[#EF4444]/45 bg-[#EF4444]/15 text-[#F87171]",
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
    "btn-3d border border-[#06B6D4]/60 bg-[#06B6D4] text-[#090B0E] font-semibold hover:bg-[#22D3EE]",
  secondary:
    "btn-3d border border-[#2C3544] bg-[#1A202B] text-[#F1F5F9] hover:border-[#3E4B5F] hover:bg-[#222A38]",
  danger:
    "btn-3d border border-[#EF4444]/55 bg-[#EF4444]/18 text-[#FCA5A5] hover:bg-[#EF4444]/28",
  ghost:
    "border border-transparent bg-transparent text-[#94A3B8] hover:bg-[#181D26] hover:text-[#F1F5F9]",
};

export function Button({
  variant = "secondary",
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant }) {
  return (
    <button
      className={cn(
        "inline-flex cursor-pointer items-center justify-center gap-2 rounded px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#06B6D4] disabled:cursor-not-allowed disabled:opacity-50",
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
        "well-3d w-full rounded px-2.5 py-1.5 text-xs text-[#F1F5F9] focus:border-[#06B6D4] focus:outline-none",
        className
      )}
      {...props}
    />
  );
}

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn("animate-pulse rounded bg-[#181D26]", className)}
      aria-hidden="true"
    />
  );
}
