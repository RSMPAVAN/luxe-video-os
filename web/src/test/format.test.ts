import { expect, test } from 'vitest'
import { day, mmss, percent, span, when } from '../format'
import { fileUrl } from '../api'
import { toCsv } from '../screens/Calendar'

test('times read like speech', () => {
  const now = new Date(2026, 11, 24, 22, 0)
  expect(day(new Date(2026, 11, 25, 1, 0), now)).toBe('tomorrow')
  expect(day(new Date(2027, 0, 15), now)).toBe('15 January 2027')
  expect(when(new Date().setHours(21, 0, 0, 0) / 1000)).toBe('9:00\u00a0pm')
  expect(span(3 * 3600 + 600)).toBe('3 hours 10 minutes')
  expect(span(50 * 3600)).toBe('2 days')
  expect(mmss(72.9)).toBe('1:12')
  expect(percent(0.004)).toBe('less than 1%')
})
test('file paths are safe in an address', () => {
  expect(fileUrl('films/1/a b#1.mp4')).toBe('/files/films/1/a%20b%231.mp4')
})
test('fixed rows go back to the checker as a proper CSV', async () => {
  const text = await toCsv([{ date: '2027-01-15', show: 'History of India', topic: 'Ships, storms and "luck"', language: 'Telugu+English', platforms: 'Instagram', notes: '', problems: ['x'] }]).text()
  expect(text).toBe('date,show,topic,language,platforms,notes\n"2027-01-15","History of India","Ships, storms and ""luck""","Telugu+English","Instagram",""')
})
