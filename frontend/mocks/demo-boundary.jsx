"use client";

import dynamic from "next/dynamic";

export default dynamic(() => import("./demo-provider"), { ssr: false });
