import { describe, expect, it } from 'vitest'
import {
  DASH,
  DIR,
  dirOf,
  fmtBytes,
  fmtCompactKRW,
  fmtDec,
  fmtInt,
  fmtKRW,
  fmtPct,
  fmtPrice,
  fmtQty,
  fmtRatePct,
  fmtSignedKRW,
  fmtSignedPct,
  fmtTokens,
  fmtUsdMicros,
} from './format.ts'

const MINUS = '\u2212'

describe('숫자 표시', () => {
  it('fmt_pct_half_up_on_strings', () => {
    const cases: [string, number | undefined, string][] = [
      ['2.5', undefined, '2.50%'],
      ['0.8649', undefined, '0.86%'],
      ['0.865', undefined, '0.87%'],
      // 부동소수로 바꾸면 1.00이 되는 값이다.
      ['1.005', undefined, '1.01%'],
      ['2.675', undefined, '2.68%'],
      ['99.995', undefined, '100.00%'],
      ['-0.865', undefined, `${MINUS}0.87%`],
      ['1.25', 0, '1%'],
      ['1.5', 0, '2%'],
      ['1.25', 1, '1.3%'],
      ['12345678901234567890.125', 2, '12,345,678,901,234,567,890.13%'],
    ]
    for (const [input, digits, expected] of cases) expect(fmtPct(input, digits), input).toBe(expected)
  })

  it('fmt_signed_no_negative_zero', () => {
    expect(fmtSignedPct('-0.86')).toBe(`${MINUS}0.86%`)
    expect(fmtSignedPct('2.5')).toBe('+2.50%')
    for (const zero of ['0', '0.00', '-0', '-0.00', '0.004', '-0.004']) expect(fmtSignedPct(zero), zero).toBe('0.00%')
    expect(fmtSignedKRW(12_300)).toBe('+12,300원')
    expect(fmtSignedKRW(-4_500)).toBe(`${MINUS}4,500원`)
    expect(fmtSignedKRW(0)).toBe('0원')
    expect(fmtSignedKRW(-0)).toBe('0원')
  })

  it('fmt_krw_grouping', () => {
    expect(fmtInt(1_234_567)).toBe('1,234,567')
    expect(fmtKRW(712_000)).toBe('712,000원')
    expect(fmtKRW(-712_000)).toBe(`${MINUS}712,000원`)
    expect(fmtQty(1_000)).toBe('1,000주')
    expect(fmtPrice(71_200)).toBe('71,200')
    expect(fmtPrice('71200.0000')).toBe('71,200')
    expect(fmtPrice('71233.3333')).toBe('71,233.33')
    expect(fmtPrice('71233.5000')).toBe('71,233.5')
  })

  it('fmt_compact_krw', () => {
    const cases: [number, string][] = [
      [9_999, '9,999원'],
      [10_000, '1만원'],
      [34_000_000, '3,400만원'],
      [12_345_678, '1,234.6만원'],
      [99_999_499, '9,999.9만원'],
      // 반올림하면 한 단위 위로 넘어간다. '10,000만원'이 아니다.
      [99_999_500, '1억원'],
      [100_000_000, '1억원'],
      [120_000_000, '1.2억원'],
      [123_456_789, '1.23억원'],
      [-34_000_000, `${MINUS}3,400만원`],
      [0, '0원'],
    ]
    for (const [input, expected] of cases) expect(fmtCompactKRW(input), String(input)).toBe(expected)
  })

  it('fmt_rate_pct', () => {
    expect(fmtRatePct('0.00015')).toBe('0.015%')
    expect(fmtRatePct('0.0015', 2)).toBe('0.15%')
    expect(fmtRatePct('0.0020')).toBe('0.200%')
    expect(fmtRatePct('0')).toBe('0.000%')
    // 소수점을 옮긴 다음에 반올림한다.
    expect(fmtRatePct('0.0000149')).toBe('0.001%')
    expect(fmtRatePct('0.0000150')).toBe('0.002%')
  })

  it('dir_of_matrix', () => {
    const cases: [number | string | null, string][] = [
      [1, 'up'],
      [-1, 'down'],
      [0, 'flat'],
      [null, 'flat'],
      ['0.01', 'up'],
      ['-0.01', 'down'],
      ['0.00', 'flat'],
      ['-0.00', 'flat'],
    ]
    for (const [input, expected] of cases) expect(dirOf(input), String(input)).toBe(expected)
    expect(DIR.up).toEqual({ cls: 'dir-up', arrow: '▲', spoken: '상승' })
    expect(DIR.down).toEqual({ cls: 'dir-down', arrow: '▼', spoken: '하락' })
    expect(DIR.flat).toEqual({ cls: 'dir-flat', arrow: '–', spoken: '보합' })
  })

  it('null_is_dash', () => {
    const formatters = [
      fmtInt,
      fmtKRW,
      fmtSignedKRW,
      fmtCompactKRW,
      fmtQty,
      fmtPrice,
      fmtPct,
      fmtSignedPct,
      fmtRatePct,
      fmtDec,
      fmtUsdMicros,
      fmtTokens,
      fmtBytes,
    ]
    for (const fmt of formatters) expect(fmt(null), fmt.name).toBe(DASH)
  })

  it('fmt_dec_tokens_bytes_usd', () => {
    expect(fmtDec('1234.5')).toBe('1,234.5')
    expect(fmtDec('1234.567', 1)).toBe('1,234.6')
    const rows: [(n: number) => string, number, string][] = [
      [fmtUsdMicros, 421_300, '$0.4213'],
      [fmtUsdMicros, 12_345_678, '$12.3457'],
      [fmtUsdMicros, -421_300, `${MINUS}$0.4213`],
      // 0으로 반올림된 음수에 부호를 남기지 않는다.
      [fmtUsdMicros, -49, '$0.0000'],
      [fmtTokens, 812, '812'],
      [fmtTokens, 12_345, '12.3k'],
      [fmtTokens, 999_949, '999.9k'],
      [fmtTokens, 999_950, '1.0M'],
      [fmtTokens, 1_200_000, '1.2M'],
      [fmtBytes, 512, '512 B'],
      [fmtBytes, 1_536, '1.5 KB'],
      [fmtBytes, 1_048_575, '1.0 MB'],
      [fmtBytes, 4_718_592, '4.5 MB'],
      [fmtBytes, 5_368_709_120, '5.0 GB'],
    ]
    for (const [fmt, input, expected] of rows) expect(fmt(input), `${fmt.name}(${input})`).toBe(expected)
  })

  it('not_a_decimal_is_shown_as_is', () => {
    // 서버가 예상 밖의 글자를 주면 지어낸 숫자 대신 받은 그대로 보인다.
    for (const text of ['NaN', 'abc', '']) expect(fmtDec(text)).toBe(text)
  })
})
