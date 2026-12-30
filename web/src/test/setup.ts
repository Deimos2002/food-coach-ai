import '@testing-library/jest-dom/vitest'
import './theme'

// jsdom has the element, not its two methods. The browser's own are checked in e2e.
HTMLDialogElement.prototype.showModal = function () {
  this.open = true
  this.querySelector<HTMLElement>('input, button, a, select')?.focus()
}
HTMLDialogElement.prototype.close = function () { this.open = false }
Element.prototype.scrollIntoView = () => undefined
