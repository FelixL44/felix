import assert from 'node:assert/strict'
import test from 'node:test'
import { ICONS, pixelIcon } from '../src/pixel.ts'

test('every icon grid is rectangular and only uses # and .', () => {
  for (const [name, grid] of Object.entries(ICONS)) {
    for (const row of grid) {
      assert.equal(row.length, grid[0].length, `${name}: row "${row}" has the wrong width`)
      assert.match(row, /^[#.]+$/, `${name}: unexpected character in "${row}"`)
    }
  }
})

test('one square per pixel, thumbDown mirrors thumbUp', () => {
  assert.equal(pixelIcon('chevronDown').d.split('M').length - 1, 7)
  const up = pixelIcon('thumbUp')
  const down = pixelIcon('thumbDown')
  assert.equal(down.width, up.width)
  assert.equal(down.d.split('M').length, up.d.split('M').length)
})
