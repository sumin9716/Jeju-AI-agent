# openapi-gen

`web/openapi.json`에서 `web/src/api/schema.d.ts`를 만드는 도구만 따로 둔 폴더다. 생성기 `openapi-typescript`는 TypeScript 5의 JS 컴파일러 API가 필요한데 앱이 쓰는 TypeScript 7에는 그 API가 없어서, 앱의 `package.json`에 넣지 않고 자기 `package.json`과 잠금 파일을 갖는다. `web/`에서 `npm --prefix tools/openapi-gen ci --no-audit --no-fund`로 설치한 뒤 `tools/openapi-gen/node_modules/.bin/openapi-typescript openapi.json -o src/api/schema.d.ts`로 만들고, 끝에 `--check`를 붙이면 파일이 최신인지 검사만 한다. 생성된 `schema.d.ts`는 손으로 고치지 않는다.
