/**
 * 명령의 멱등 키(UUID v4). 36자라 서버의 형식 검사(8~128자, 출력 가능한 ASCII)를 만족한다.
 *
 * `crypto.randomUUID`는 보안 문맥(https, 127.0.0.1)에만 있다. 명령 버튼은 그려질 때 키를 만들므로, 그것을
 * 쓰면 다른 주소를 http로 열었을 때 긴급 정지 버튼을 포함한 셸 전체가 사라진다.
 */
export function newIdempotencyKey(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  // UUID v4의 자리 표시: 판 번호 4와 변형 비트 10.
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
  return hex.replace(/^(.{8})(.{4})(.{4})(.{4})/, '$1-$2-$3-$4-')
}
