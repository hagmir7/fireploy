"use client";

import Link from "next/link";
import { useI18n } from "@/components/locale-provider";

export default function BrandLink({ className = "" }) {
  const { href } = useI18n();
  return <Link className={`inline-flex min-h-10 items-center gap-2 text-base font-bold tracking-tight text-slate-900 ${className}`} href={href("/")} dir="ltr"><span className="flex size-7 items-center justify-center rounded-lg bg-teal-500 text-xs font-bold text-slate-950" aria-hidden="true">F</span>fireploy<span className="-ms-2 text-teal-600">.</span></Link>;
}
