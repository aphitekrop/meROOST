// Extract the exact Java text blocks, so the recovery behavior is tested without an emulator.
import { readFileSync } from 'node:fs';
export const scripts = [...readFileSync(new URL('../android/app/src/main/java/org/meroost/app/ShellRecovery.java', import.meta.url), 'utf8').matchAll(/return """\n([\s\S]*?)\n\s*""";/g)].map((m) => m[1]);
