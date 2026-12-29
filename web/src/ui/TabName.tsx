/** The tab's name beside the light and dark switch. A computer shows it in the top row already. */
export function TabName({ children }: { children: string }) {
  return <p className="tab-name">{children}</p>
}
