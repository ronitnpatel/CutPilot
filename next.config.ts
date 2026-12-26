import type { NextConfig } from "next";
const config: NextConfig = {
  devIndicators: false,
  outputFileTracingExcludes: { "/*": ["./.venv/**/*", "./.cutpilot/**/*"] },
};
export default config;
