import { expect, test } from '@playwright/test'

test('shows the player workspace and switches streaming protocols', async ({ page }) => {
  await page.goto('/')

  await expect(page.getByRole('heading', { name: 'Player Video.js' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Playback diagnostics' })).toBeVisible()
  await expect(page.getByText('Your stream appears here')).toBeVisible()

  await page.getByRole('tab', { name: /WHEP/ }).click()
  await expect(page.getByLabel('WHEP endpoint URL')).toBeVisible()
  await expect(page.getByLabel('ICE servers')).toBeVisible()

  await page.getByRole('tab', { name: 'HLS' }).click()
  await expect(page.getByLabel('HLS playlist URL')).toBeVisible()
})

test('surfaces invalid WHEP configuration instead of silently connecting', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('tab', { name: /WHEP/ }).click()
  await page.getByLabel('WHEP endpoint URL').fill('rtmp://localhost/live')
  await page.getByRole('button', { name: 'Connect stream' }).click()

  await expect(page.getByRole('alert')).toHaveText('The stream URL must use HTTP or HTTPS.')
})

test('keeps the player controls within a mobile viewport', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')

  await expect(page.getByRole('tab', { name: /WHEP/ })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Playback diagnostics' })).toBeVisible()
  expect(await page.locator('body').evaluate((element) => element.scrollWidth)).toBeLessThanOrEqual(390)
})
