# 이 포크에 대해 (rlaeogus031128/snowlit)

[jaein4722/snowlit](https://github.com/jaein4722/snowlit) 0.3.1을 가져와서 개인용으로 고친 저장소입니다.
원본과 같은 AGPL-3.0-or-later를 따릅니다. 혼자 쓰는 건 상관없고, 남에게 배포하거나 서버로 열어 주면
고친 소스도 같이 공개해야 합니다.

## 원본에 없는 것

- **논문별 노트**: 리더 오른쪽 "노트·태그" 탭. Markdown으로 쓰고 미리보기, 입력이 멈추면 자동 저장.
  논문 폴더의 `notes.md`로 남아서 Snowlit 밖에서도 열 수 있고, PDF를 바꿔도 지워지지 않습니다.
  `[p.3]`처럼 쓰면 그 쪽으로 가는 링크가 됩니다.
- **Markdown 내보내기**: 태그 + 노트 + 내 하이라이트(색, 쪽, 하이라이트에 단 메모)를 파일 하나로.
- **태그**: 리더의 "노트·태그" 탭에서 달기(기존 태그 자동완성), 라이브러리 왼쪽 "태그" 목록으로 거르기,
  목록의 `#태그`를 눌러 거르기, 여러 편 골라서 한 번에 태그 달기/빼기. 대소문자만 다른 태그는 하나로 칩니다.
- **MCP 도구** (`snowlit mcp`, 모두 읽기 전용):
  - `get_annotations(paper_id, as_markdown=false)`: 한 논문의 태그, 노트, 내가 단 하이라이트와 메모
  - `list_annotations(folder_id, tag, query, limit)`: 노트나 하이라이트가 있는 논문들을 한 번에
  - `list_tags()`: 태그와 논문 수
  - `search_papers`에 `tag` 인자 추가, 결과에 태그 포함
  - `paper_card`에 "Reader's notes"(태그, 노트, 내 하이라이트) 섹션 추가
- **HTTP API**: `GET /api/tags`, `GET /api/papers?tag=`, `GET|PUT /api/papers/{id}/note`,
  `GET /api/papers/{id}/reader-notes`, `GET /api/papers/{id}/notes.md`, `GET /api/reader-notes`,
  `POST /api/papers/batch`의 `add_tag` / `remove_tag`.
- **한꺼번에 가져오기** (`snowlit import`): PDF, 폴더, ZIP, `.bib`, 논문 목록(`.txt`)을 실행 중인 Snowlit에 한 번에 넣습니다.
  Moonlight에서 내보낸 PDF 묶음과 `.bib`를 옮기려고 만들었습니다. 아래 "다른 도구에서 옮겨 오기" 참고.
- **데스크톱 앱 업데이트 주소**를 이 저장소로 바꿨습니다. 원본 릴리스가 고친 앱을 덮어쓰지 않습니다.
  (이 저장소에 릴리스가 없으면 업데이트 확인은 조용히 실패하고 끝납니다.)

## 설치 (Python 패키지, 가장 간단)

```bash
git clone https://github.com/rlaeogus031128/snowlit.git
cd snowlit
uv tool install --force -e "./backend[mcp]"   # 고친 코드가 바로 반영되는 설치
snowlit                                       # 브라우저에서 열림 (기본 http://localhost:8765)
```

- 원본 데스크톱 앱과 설정 폴더·라이브러리 폴더를 같이 씁니다. 원본 앱이 켜져 있으면 그 서버가 8765 포트를
  쓰고 있으니, 원본 앱을 끄고 `snowlit`을 실행하세요.
- 화면(`frontend/src`)을 고쳤다면 `cd frontend && npm install && npm run build`로 다시 빌드하세요.

## 다른 도구에서 옮겨 오기 (Moonlight 등)

Moonlight에는 라이브러리를 한꺼번에 내보내는 기능이 없어서, 논문 목록을 적은 `.txt` 파일로 옮깁니다.
한 줄에 논문 하나씩, arXiv 번호나 링크, DOI, PDF 링크, 또는 제목만 적으면 됩니다. `#`로 시작하는 줄은 무시합니다.

```text
# moonlight.txt
2304.02643
https://arxiv.org/abs/1706.03762
10.1145/3292500.3330701
Masked Autoencoders Are Scalable Vision Learners
```

```bash
snowlit                                   # 먼저 켜 두기 (다른 터미널)
snowlit import moonlight.txt --folder Moonlight --tag moonlight
```

- arXiv 번호는 PDF까지, DOI는 서지 정보만 받아 옵니다.
- 제목만 적은 줄은 dblp·Crossref·arXiv에서 찾아 확실히 맞는 것만 넣고, arXiv에 있으면 PDF도 받습니다.
  못 찾은 제목은 끝에 목록으로 보여 주니, 직접 넣거나 arXiv 번호·DOI를 적어 다시 실행하세요.
- 조회 간격 때문에 한 편에 몇 초씩 걸립니다. 켜 두고 기다리면 됩니다.
- 이미 있는 논문은 건너뜁니다. 중간에 끊겼으면 같은 명령을 다시 실행하세요.
- Moonlight의 하이라이트·메모는 옮겨지지 않습니다.

다른 도구에서 받은 PDF, 폴더, ZIP, `.bib`도 같은 명령으로 넣을 수 있습니다.

```bash
snowlit import ~/Downloads/papers.zip ~/Downloads/library.bib --folder Imported
```

- ZIP이나 폴더 안의 하위 폴더는 `--folder`로 준 폴더 아래 같은 이름의 폴더가 됩니다 (`--flat`이면 한 폴더에).
- PDF는 평소 업로드와 똑같이 들어가서 서지 정보는 dblp·Crossref·arXiv에서 찾습니다.
- `.bib`는 PDF를 다 넣은 뒤에 가져오므로 방금 넣은 논문과 맞춰지고, 인용 키를 그대로 씁니다 (`--new-keys`면 새로 만듦).
- 먼저 `--dry-run`으로 무엇이 들어갈지 볼 수 있습니다.

## MCP 연결 (Claude Code 예시)

```bash
claude mcp add snowlit -- "$(which snowlit)" mcp     # Snowlit이 켜져 있어야 함
```

Windows PowerShell에서는 `$(which snowlit)` 대신 `(Get-Command snowlit).Source`.
"이 논문에 내가 단 하이라이트랑 노트 보여줘", "#polyp 태그 논문들 메모 정리해줘"처럼 부르면 됩니다.

## 데스크톱 앱으로 쓰고 싶다면

Rust, Node, Python이 필요합니다: `cd desktop && npm install && npm run sidecar && npm run build`.
직접 빌드한 앱은 서명되지 않았습니다. 자동 업데이트까지 쓰려면 `tauri signer generate`로 키를 만들고
`desktop/src-tauri/tauri.conf.json`의 `pubkey`를 내 키로 바꾼 뒤, 이 저장소에 `latest.json`이 든 릴리스를 올려야 합니다.

## 원본 업데이트 받아오기

```bash
git remote add upstream https://github.com/jaein4722/snowlit.git   # 한 번만
git fetch upstream && git merge upstream/main
cd frontend && npm run build    # 충돌을 풀었다면 화면을 다시 빌드
```

원본이 노트·태그를 따로 만들면(로드맵 17, 18번) 충돌이 날 수 있습니다. 그때는 원본 쪽을 기준으로 맞추는 게 편합니다.
