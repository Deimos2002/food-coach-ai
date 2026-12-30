import { expect, test } from '@playwright/test'

/**
 * End-to-end smoke test against the REAL backend (see docs/dev-setup.md): dev-auth JWKS server,
 * uvicorn backend, and a Postgres database with Ciqual imported. Runs at a phone viewport
 * (390x844) and walks the core logging loop plus a resize check for horizontal scroll.
 */
test('log, complete, delete, weigh, and fit on a phone', async ({ page }) => {
  await page.goto('/')

  // 1. Open Today.
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()

  // 2. Open the Add page for breakfast.
  const breakfast = page.getByTestId('meal-breakfast')
  await breakfast.getByRole('button', { name: 'Add to Breakfast' }).click()

  // 3. Search "pain" and pick the first result.
  await page.getByRole('searchbox').fill('pain')
  const results = page.getByRole('list', { name: 'Search results' })
  await results.getByRole('listitem').first().locator('.food-name').click()

  // 4. Enter 60 g and add it. Expect it on the Add page, then in the meal with an energy value.
  await page.getByLabel('Amount').fill('60')
  await page.getByRole('button', { name: 'Add to breakfast' }).click()
  await expect(page.getByRole('button', { name: /^Undo / })).toBeVisible()
  await page.getByRole('link', { name: 'Today' }).click()

  const itemRow = breakfast.getByRole('listitem').first()
  await expect(itemRow).toBeVisible()
  await expect(breakfast.getByRole('group', { name: 'Meal energy' })).not.toContainText('not known')

  // 5. Mark the day complete. Expect "Complete".
  await page.getByRole('button', { name: 'Mark day complete' }).click()
  await expect(page.getByText('Complete ✓')).toBeVisible()

  // 6. Delete the item. Expect the status to show "Partial".
  await itemRow.getByRole('button').click()
  const editDialog = page.getByRole('dialog', { name: 'Edit item' })
  await editDialog.getByRole('button', { name: 'Delete' }).click()
  await editDialog.getByRole('button', { name: 'Confirm delete' }).click()
  await expect(page.getByText('Partial')).toBeVisible()

  // 7. Log a weight of 72.5 on Trends. Expect it there.
  await page.getByRole('link', { name: 'Trends' }).click()
  await page.getByLabel("Today's weight (kg)").fill('72.5')
  await page.getByRole('button', { name: 'Log weight' }).click()
  await expect(page.getByText(/72[.,]5/).first()).toBeVisible()

  // 8. Resize to 360 px wide. Expect no horizontal scroll.
  await page.setViewportSize({ width: 360, height: 800 })
  const hasHorizontalScroll = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  )
  expect(hasHorizontalScroll).toBe(false)
})
