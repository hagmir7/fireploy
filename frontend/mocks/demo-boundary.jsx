"use client";

import dynamic from "next/dynamic";

const DemoBoundary = process.env.NODE_ENV === "development"
  ? dynamic(() => import("./demo-provider"), { ssr: false })
  : null;

export default DemoBoundary;
