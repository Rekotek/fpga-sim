// The production configuration with other tests: e2e/tests/prod-mask.spec.ts starts it to see that a key does not
// get into the output and the reports. It takes the production file itself, so a mask removed from there fails the check.
import prod from "../playwright.prod.config";

export default { ...prod, testDir: ".", testMatch: "leak.case.ts", outputDir: process.env.MASK_OUT ?? "" };
