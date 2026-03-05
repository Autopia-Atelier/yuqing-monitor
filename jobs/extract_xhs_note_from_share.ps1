param(
  [Parameter(Mandatory = $true)]
  [string]$Url,

  [string]$OutFile = "",

  [switch]$DescOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Decode-JsonEscapedString {
  param([string]$Text)
  if ($null -eq $Text -or $Text -eq "") {
    return ""
  }
  return [System.Text.RegularExpressions.Regex]::Unescape($Text)
}

function Get-JsonObjectAfterKey {
  param(
    [Parameter(Mandatory = $true)][string]$Text,
    [Parameter(Mandatory = $true)][string]$Key
  )

  $keyIdx = $Text.IndexOf($Key)
  if ($keyIdx -lt 0) { return $null }

  $startIdx = $Text.IndexOf("{", $keyIdx + $Key.Length)
  if ($startIdx -lt 0) { return $null }

  $depth = 0
  $inString = $false
  $escaped = $false

  for ($i = $startIdx; $i -lt $Text.Length; $i++) {
    $ch = $Text[$i]

    if ($inString) {
      if ($escaped) {
        $escaped = $false
        continue
      }
      if ($ch -eq "\") {
        $escaped = $true
        continue
      }
      if ($ch -eq '"') {
        $inString = $false
      }
      continue
    }

    if ($ch -eq '"') {
      $inString = $true
      continue
    }

    if ($ch -eq "{") {
      $depth++
      continue
    }

    if ($ch -eq "}") {
      $depth--
      if ($depth -eq 0) {
        return $Text.Substring($startIdx, $i - $startIdx + 1)
      }
    }
  }

  return $null
}

function Normalize-JsonLikeText {
  param([string]$Text)
  if (-not $Text) { return $Text }
  $normalized = $Text
  $normalized = [regex]::Replace($normalized, '(?<=[:\[,])\s*undefined(?=\s*[,}\]])', 'null')
  $normalized = [regex]::Replace($normalized, '(?<=[:\[,])\s*NaN(?=\s*[,}\]])', 'null')
  $normalized = [regex]::Replace($normalized, '(?<=[:\[,])\s*Infinity(?=\s*[,}\]])', 'null')
  $normalized = [regex]::Replace($normalized, '(?<=[:\[,])\s*-Infinity(?=\s*[,}\]])', 'null')
  return $normalized
}

function Parse-JsonLikeToObject {
  param([string]$Text)
  if (-not $Text) { return $null }

  Add-Type -AssemblyName System.Web.Extensions
  $serializer = New-Object System.Web.Script.Serialization.JavaScriptSerializer
  $serializer.MaxJsonLength = [int]::MaxValue
  $serializer.RecursionLimit = 2048
  return $serializer.DeserializeObject((Normalize-JsonLikeText $Text))
}

if ($Url -notmatch "^https?://") {
  throw "Url must start with http:// or https://"
}

$noteIdFromUrl = $null
if ($Url -match "/explore/(?<id>[0-9a-fA-F]{24})") {
  $noteIdFromUrl = $Matches["id"].ToLower()
}

$headers = @{
  "User-Agent" = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148"
  "Referer"    = "https://servicewechat.com/"
}

$resp = Invoke-WebRequest -Uri $Url -Headers $headers -MaximumRedirection 5
$html = $resp.Content

if (-not ($html -match "window\.__INITIAL_STATE__=")) {
  throw "Failed to find window.__INITIAL_STATE__ in response HTML."
}

# If noteId exists in URL, prioritize it. Otherwise fall back to first noteId in page state.
$noteId = $noteIdFromUrl
if (-not $noteId) {
  $mAnyId = [regex]::Match($html, '"noteId":"(?<id>[0-9a-fA-F]{24})"')
  if (-not $mAnyId.Success) {
    throw "Failed to find noteId in page data."
  }
  $noteId = $mAnyId.Groups["id"].Value.ToLower()
}

$idEscaped = [regex]::Escape($noteId)

# Pull note object and commentData object from INITIAL_STATE.
$noteJsonText = Get-JsonObjectAfterKey -Text $html -Key ('"' + $noteId + '":')
$commentJsonText = Get-JsonObjectAfterKey -Text $html -Key '"commentData":'

$noteObj = Parse-JsonLikeToObject -Text $noteJsonText
$commentObj = Parse-JsonLikeToObject -Text $commentJsonText

# Fallback for desc if note object parse fails.
$mDesc = [regex]::Match(
  $html,
  '"noteId":"' + $idEscaped + '".*?"desc":"(?<desc>(?:\\.|[^"\\])*)"',
  [System.Text.RegularExpressions.RegexOptions]::Singleline
)
$desc = ""
if ($noteObj -and $noteObj.ContainsKey("desc")) {
  $desc = [string]$noteObj["desc"]
} elseif ($mDesc.Success) {
  $desc = Decode-JsonEscapedString $mDesc.Groups["desc"].Value
}

if (-not $desc) {
  throw "Failed to extract note desc for noteId=$noteId."
}

$title = ""
$author = ""
if ($noteObj) {
  if ($noteObj.ContainsKey("title")) { $title = [string]$noteObj["title"] }
  if ($noteObj.ContainsKey("user") -and $noteObj["user"] -and $noteObj["user"].ContainsKey("nickName")) {
    $author = [string]$noteObj["user"]["nickName"]
  }
}

# Fallback fields around noteId block in case note.raw cannot be parsed.
if (-not $title) {
  $mTitle = [regex]::Match(
    $html,
    '"noteId":"' + $idEscaped + '".*?"title":"(?<title>(?:\\.|[^"\\])*)".*?"desc"',
    [System.Text.RegularExpressions.RegexOptions]::Singleline
  )
  if ($mTitle.Success) {
    $title = Decode-JsonEscapedString $mTitle.Groups["title"].Value
  }
}

if (-not $author -and $mDesc.Success) {
  $nearLen = [Math]::Min(8000, $html.Length - $mDesc.Index)
  if ($nearLen -gt 0) {
    $near = $html.Substring($mDesc.Index, $nearLen)
    $mAuthorNear = [regex]::Match(
      $near,
      '"user":\{"nickName":"(?<author>(?:\\.|[^"\\])*)"',
      [System.Text.RegularExpressions.RegexOptions]::Singleline
    )
    if ($mAuthorNear.Success) {
      $author = Decode-JsonEscapedString $mAuthorNear.Groups["author"].Value
    }
  }
}

if (-not $author) {
  $mAuthorDirect = [regex]::Match(
    $html,
    '"noteId":"' + $idEscaped + '".*?"user":\{[^}]*"nickName":"(?<author>(?:\\.|[^"\\])*)"',
    [System.Text.RegularExpressions.RegexOptions]::Singleline
  )
  if ($mAuthorDirect.Success) {
    $author = Decode-JsonEscapedString $mAuthorDirect.Groups["author"].Value
  }
}

$result = [ordered]@{
  noteId    = $noteId
  sourceUrl = $Url
  fetchedAt = (Get-Date).ToString("s")
  note      = [ordered]@{
    title        = $title
    author       = $author
    desc         = $desc
    raw          = $noteObj
  }
  comments  = [ordered]@{
    summary      = if ($commentObj) {
      [ordered]@{
        commentCountL1 = $commentObj["commentCountL1"]
        commentCount   = $commentObj["commentCount"]
        loadedL1Count  = if ($commentObj.ContainsKey("comments") -and $commentObj["comments"]) { $commentObj["comments"].Count } else { 0 }
        hasMore        = $commentObj["hasMore"]
        cursor         = $commentObj["cursor"]
        isComplete     = if ($commentObj.ContainsKey("hasMore")) { -not [bool]$commentObj["hasMore"] } else { $false }
      }
    } else {
      [ordered]@{
        commentCountL1 = $null
        commentCount   = $null
        loadedL1Count  = 0
        hasMore        = $null
        cursor         = $null
        isComplete     = $false
      }
    }
    list         = if ($commentObj -and $commentObj.ContainsKey("comments")) { $commentObj["comments"] } else { @() }
    raw          = $commentObj
  }
}

if ($OutFile) {
  $dir = Split-Path -Parent $OutFile
  if ($dir -and -not (Test-Path -LiteralPath $dir)) {
    New-Item -ItemType Directory -Path $dir -Force | Out-Null
  }
  ($result | ConvertTo-Json -Depth 5) | Set-Content -Path $OutFile -Encoding UTF8
}

if ($DescOnly) {
  Write-Output $result.note.desc
} else {
  $result | ConvertTo-Json -Depth 50
}
