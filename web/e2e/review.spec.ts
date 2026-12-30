import { expect, test, type Page } from '@playwright/test'

/**
 * What the review of 30 December 2026 found in the browser, replayed against the REAL backend
 * (see docs/dev-setup.md, like smoke.spec.ts). Uses days of its own in November 2026.
 */
const today = () => new Date().toLocaleDateString('sv')

async function addFood(page: Page, day: string, meal: string, food: string) {
  await page.goto(`/day/${day}`)
  await page.getByTestId(`meal-${meal}`).getByLabel(/^Add to/).click()
  await page.getByRole('searchbox').fill(food)
  await page.getByRole('list', { name: 'Search results' }).getByRole('listitem').first().getByRole('button', { name: /^Add \d/ }).click()
  await expect(page.getByRole('button', { name: /^Undo / }).first()).toBeVisible()
  await page.goto(`/day/${day}`)
}

test('the last food and the way to the meals are on the first phone screen', async ({ page }) => {
  await addFood(page, '2026-11-03', 'lunch', 'lentilles')
  const free = 844 - 118 // above the tabs and the log bar
  for (const name of [/^Last added: /, /^All meals/]) {
    const box = await page.getByRole('button', { name }).boundingBox()
    expect(box!.y + box!.height).toBeLessThan(free)
  }
  await page.getByRole('button', { name: /^All meals/ }).click()
  await expect(page.getByRole('heading', { name: 'Meals' })).toBeInViewport()
  await page.getByRole('button', { name: /^Last added: / }).click()
  await expect(page.getByRole('dialog', { name: 'Edit item' })).toBeVisible()
})

test('dialogs hold the keyboard, close on Escape and give the focus back', async ({ page }) => {
  await page.goto('/me')
  const open = page.getByRole('button', { name: 'Delete all my data' })
  await open.click()
  const dialog = page.getByRole('dialog', { name: 'Delete all my data' })
  await expect(dialog.getByLabel(/Type DELETE/)).toBeFocused()
  const inside = () => page.evaluate(() => document.activeElement === document.body || !!document.activeElement?.closest('dialog'))
  for (const key of ['Tab', 'Tab', 'Tab', 'Shift+Tab', 'Shift+Tab', 'Shift+Tab', 'Shift+Tab']) {
    await page.keyboard.press(key)
    expect(await inside()).toBe(true)
  }
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(open).toBeFocused()
})

test('a week keeps its address: copied, reloaded, back, and over the new year', async ({ page }) => {
  await page.goto('/week/2026-W52')
  await expect(page.getByText('21 Dec – 27 Dec')).toBeVisible()
  await page.reload()
  await expect(page.getByText('21 Dec – 27 Dec')).toBeVisible()
  await page.getByRole('button', { name: 'Next week' }).click()
  await expect(page.getByText('28 Dec – 3 Jan')).toBeVisible()
  await page.goBack()
  await expect(page.getByText('21 Dec – 27 Dec')).toBeVisible()
  await expect(page).toHaveURL(/\/week\/2026-W52$/)
  await page.getByRole('button', { name: /your coach/i }).click()
  await expect(page.getByRole('heading', { name: 'Your coach' })).toBeInViewport()
})

test('trying a dish leaves the logged figures alone, and an interrupted dish leaves nothing behind', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 })
  await page.goto('/')
  const idea = page.locator('.idea').first()
  await expect(idea).toBeVisible()
  const logged = await page.locator('.energy').innerText()
  const before = await page.locator('.item-row').count()
  await idea.click()
  const preview = page.getByRole('region', { name: 'Preview' })
  await expect(preview.getByRole('button', { name: /^Add to/ })).toBeInViewport()
  await expect(preview.getByRole('button', { name: 'Cancel' })).toBeInViewport()
  expect(await page.locator('.energy').innerText()).toBe(logged)

  // The answer is lost after the server saved the dish: the retry gives that same dish.
  let calls = 0
  await page.route(/\/meals\/\d+\/foods$/, async (route) => {
    if (route.request().method() !== 'POST') return route.continue()
    calls++
    if (calls === 1) return route.fulfill({ status: 503, json: { detail: 'busy' } })
    if (calls === 2) { await route.fetch(); return route.abort() }
    return route.continue()
  })
  await preview.getByRole('button', { name: /^Add to/ }).click()
  await expect(preview.getByRole('alert')).toContainText('Nothing was added')
  await page.reload()
  await expect(page.locator('.energy')).toHaveText(logged)
  expect(await page.locator('.item-row').count()).toBe(before)

  await page.locator('.idea').first().click()
  await preview.getByRole('button', { name: /^Add to/ }).click()
  await expect(page.getByText(/^Added to /)).toBeVisible()
  expect(calls).toBe(3)
  const rows = await page.locator('.item-row').count()
  await page.goto(`/day/${today()}`)
  await expect(page.locator('.item-row')).toHaveCount(rows)
  await page.goto('/')
  const names = await page.locator('.meal-card li li .item-row, .meal-card li ul .item-row').allInnerTexts()
  expect(new Set(names).size).toBe(names.length)
})

test('no page scrolls sideways, at any width', async ({ page }) => {
  for (const width of [320, 390, 768, 1280]) {
    await page.setViewportSize({ width, height: 800 })
    for (const path of ['/', '/day/2026-11-03', '/week', '/week/2026-W45', '/trends', '/me', '/profile', '/me/advanced']) {
      await page.goto(path, { waitUntil: 'networkidle' })
      const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
      expect(over, `${path} at ${width}`).toBeLessThanOrEqual(0)
    }
  }
})
