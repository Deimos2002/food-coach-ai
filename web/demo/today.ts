/** The demo is always on Wednesday 30 December 2026, after lunch: the last day of its log. */
export class DemoDate extends Date {
  constructor(...args: [] | [string | number | Date] | [number, number, number?, number?, number?, number?, number?]) {
    if (args.length === 0) super(2026, 11, 30, 14)
    else super(...(args as [string]))
  }
}
