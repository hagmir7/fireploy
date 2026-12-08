import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { locales, localizedPath, stripLocale } from "../lib/i18n/routing.mjs";

test("English uses clean URLs and switching replaces the existing prefix", () => {
  assert.equal(localizedPath("/login", "en"), "/login");
  assert.equal(localizedPath("/ar/login", "en"), "/login");
  assert.equal(localizedPath("/fr/login", "ar"), "/ar/login");
  assert.equal(localizedPath("/en/login", "es"), "/es/login");
  assert.equal(stripLocale("/archive"), "/archive");
  for (const locale of locales) {
    assert.equal(localizedPath("/", locale), locale === "en" ? "/" : `/${locale}`);
  }
});

test("language switches preserve verification/reset tokens and URL fragments", () => {
  assert.equal(localizedPath("/fr/reset-password?key=abc%3A123#form", "ar"), "/ar/reset-password?key=abc%3A123#form");
  assert.equal(localizedPath("/es?next=login", "en"), "/?next=login");
  assert.equal(localizedPath("/ar?next=login#form", "fr"), "/fr?next=login#form");
  assert.throws(() => localizedPath("https://example.com", "fr"));
  assert.throws(() => localizedPath("//example.com", "fr"));
  assert.throws(() => localizedPath("/login", "de"));
});

test("every language has complete messages and matching interpolation placeholders", () => {
  const dictionaries = Object.fromEntries(locales.map((locale) => [locale, JSON.parse(readFileSync(new URL(`../messages/${locale}.json`, import.meta.url), "utf8"))]));
  const expected = Object.keys(dictionaries.en).sort();
  const placeholders = (value) => [...value.matchAll(/\{(\w+)\}/g)].map((match) => match[1]).sort();
  for (const [locale, messages] of Object.entries(dictionaries)) {
    assert.deepEqual(Object.keys(messages).sort(), expected, `Missing/extra keys in ${locale}`);
    for (const key of expected) {
      assert.equal(typeof messages[key], "string");
      assert(messages[key].trim(), `${locale}.${key} must not be empty`);
      assert.deepEqual(placeholders(messages[key]), placeholders(dictionaries.en[key]), `${locale}.${key}`);
    }
  }
});
