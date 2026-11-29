# Third-Party Licenses & Attribution

Stream2Shorts AI is original code, licensed MIT (see `LICENSE`).
The following projects were **inspected during development** for ideas and
architecture reference. MIT-licensed projects are listed here with their
notices as required by their license terms.

---

## MIT-licensed reference projects

### OpenShorts
- Repository: https://github.com/mutonby/openshorts
- License: MIT

```
MIT License

Copyright (c) 2024 OpenShorts

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### OpenSource Clipping
- Repository: https://github.com/NaufalRizqullah/opensource-clipping
- License: MIT

```
MIT License

Copyright (c) 2026 Muhammad Naufal Rizqullah

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### LibreCuts
- Repository: https://github.com/tharunbirla/LibreCuts
- License: MIT

```
MIT License

Copyright (c) 2024 Tharun Birla

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## Architecture-inspiration only (code NOT reused)

### beyondgtaclips
- Repository: https://github.com/beyondtahir/beyondgtaclips
- License: custom — free to *use* the tool, but **no redistribution or
  modified copies** without written permission from Beyond Tahir.

Stream2Shorts AI studied its workflow concepts (skip menus/waiting rooms,
story-shaped cuts, factual hooks, style templates) but **contains zero code**
from that repository, because its license does not permit redistribution.
Any resemblance is conceptual only.

---

## Runtime dependencies

Backend (PyPI, each under its own license): FastAPI (MIT), Uvicorn
(BSD-3), yt-dlp (Unlicense), Faster-Whisper (MIT), CTranslate2 (MIT),
OpenCV (Apache-2.0), NumPy (BSD-3), Pillow (MIT-CMU), Pydantic (MIT),
Python-multipart (Apache-2.0), requests (Apache-2.0).

Frontend (npm): Next.js (MIT), React (MIT), Tailwind CSS (MIT),
TypeScript (Apache-2.0), Vitest (MIT), ESLint (MIT).

FFmpeg: LGPL-2.1/GPL (built per distribution). Fonts: DejaVu (free license),
Liberation (OFL).

Optional services (user-provided keys): Google Gemini API (Google ToS),
Pexels API (Pexels license — free to use, attribution appreciated).
