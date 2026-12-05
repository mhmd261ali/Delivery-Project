const MOBILE_8 = new Set(["70", "71", "76", "78", "79", "81"]);

export function normalizeLbPhone(raw: string): string {
  let text = raw.trim().replace(/[\s\-().]/g, "");
  if (text.startsWith("00")) text = `+${text.slice(2)}`;
  let national = "";
  if (text.startsWith("+")) {
    const digits = text.replace(/\D/g, "");
    if (!digits.startsWith("961")) throw new Error("Only Lebanese +961 numbers are accepted");
    national = digits.slice(3);
  } else {
    const digits = text.replace(/\D/g, "");
    if (digits.startsWith("961") && digits.length > 8) national = digits.slice(3);
    else if (digits.startsWith("0")) national = digits.slice(1);
    else national = digits;
  }
  const valid7 = national.length === 7 && "13456789".includes(national[0]);
  const valid8 = national.length === 8 && MOBILE_8.has(national.slice(0, 2));
  if (!valid7 && !valid8) throw new Error("Enter a valid Lebanese mobile or landline number");
  return `+961${national}`;
}
