import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@fontsource/noto-sans-arabic/400.css";
import "@fontsource/noto-sans-arabic/500.css";
import "@fontsource/noto-sans-arabic/600.css";
import "@fontsource/noto-sans-arabic/700.css";
import "@fontsource/tajawal/400.css";
import "@fontsource/tajawal/500.css";
import "@fontsource/tajawal/700.css";
import "../globals.css";
import Navigation from "@/components/navigation";
import { notFound } from "next/navigation";
import { LocaleProvider } from "@/components/locale-provider";
import { locales } from "@/lib/i18n/routing.mjs";
import { getDictionary } from "@/lib/i18n/dictionaries";
import DemoBoundary from "@/mocks/demo-boundary";

export function generateStaticParams() {
  return locales.map((locale) => ({ locale }));
}

export async function generateMetadata({ params }) {
  const { locale } = await params;
  if (!locales.includes(locale)) notFound();
  const messages = await getDictionary(locale);
  return { title: messages["meta.title"], description: messages["meta.description"] };
}

export default async function RootLayout({ children, params }) {
  const { locale } = await params;
  if (!locales.includes(locale)) notFound();
  const messages = await getDictionary(locale);
  const demo = process.env.NODE_ENV === "development" && process.env.NEXT_PUBLIC_WORKSPACE_DEMO === "1";
  const content = <><Navigation />{children}</>;
  return (
    <html lang={locale} dir={locale === "ar" ? "rtl" : "ltr"}>
      <body className="min-h-screen bg-slate-50 text-slate-900 antialiased">
        <LocaleProvider locale={locale} messages={messages}>
          {demo ? <DemoBoundary>{content}</DemoBoundary> : content}
        </LocaleProvider>
      </body>
    </html>
  );
}
