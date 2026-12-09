/**
 * Radar on Intschool — registers the packaged skill with the profile's skill registry,
 * and keeps the report fresh once per working day.
 *
 * The skill body carries an absolute kit path so the agent can run the collector and
 * renderer from wherever the bundle was installed, including after an update.
 *
 * Auto refresh: while DSH is running, a timer checks every 5 minutes. A refresh happens at
 * most once per Monday–Friday, only after DSH has been open 10 minutes, and only while the
 * Mac is idle (or after DSH has been open 90 minutes, so a busy day still gets one run).
 * It never blocks the UI: collect/render run as child processes.
 */
import { execFile, execSync } from 'node:child_process'
import { appendFileSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const SKILL_FILE = join(here, 'skills', 'radar-on-intschool', 'SKILL.md')
const POINTER = join(homedir(), '.radar-kit')
const PY = '/usr/bin/python3'

function frontmatter(text) {
  const match = /^---\r?\n([\s\S]*?)\r?\n---\r?\n([\s\S]*)$/.exec(text)
  if (!match) throw new Error(`missing frontmatter in ${SKILL_FILE}`)
  const meta = {}
  for (const line of match[1].split(/\r?\n/)) {
    const at = line.indexOf(':')
    if (at <= 0) continue
    meta[line.slice(0, at).trim()] = line.slice(at + 1).trim().replace(/^["']|["']$/g, '')
  }
  return { meta, body: match[2] }
}

/** The kit that holds the teacher's data: an explicit pointer wins over the bundled copy. */
function resolveKit() {
  try {
    if (process.env.RADAR_KIT) return process.env.RADAR_KIT
    if (existsSync(POINTER)) {
      const pointed = readFileSync(POINTER, 'utf8').trim()
      if (pointed) return pointed
    }
  } catch {
    /* fall through to the bundled kit */
  }
  return join(here, 'kit')
}

export const name = 'radar-on-intschool-skill'
export const inject = ['skills']

export function apply(ctx) {
  ctx.effect(() => {
    const { meta, body } = frontmatter(readFileSync(SKILL_FILE, 'utf8'))
    const content = body.split('{{KIT_DIR}}').join(join(here, 'kit'))
    const dispose = ctx.skills.register({
      name: meta.name,
      source: 'bundled',
      description: meta.description,
      whenToUse: meta.whenToUse,
      content,
      invocation: { modelInvocable: true, userInvocable: true },
    })
    return () => dispose()
  })

  ctx.effect(() => startAutoRefresh(ctx, resolveKit()))
}

function startAutoRefresh(ctx, kit) {
  const stamp = join(kit, 'data', '.auto_refresh_date')
  const lock = join(kit, 'data', '.auto_refresh.lock')
  const logFile = join(kit, 'data', 'auto_refresh.log')

  const log = (msg) => {
    try {
      appendFileSync(logFile, `${new Date().toISOString()} ${msg}\n`)
    } catch {
      /* logging must never break the plugin */
    }
  }

  const today = () => {
    const d = new Date()
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  }

  const idleSeconds = () => {
    try {
      const out = execSync(
        "ioreg -c IOHIDSystem | awk '/HIDIdleTime/ {print int($NF/1000000000); exit}'",
        { encoding: 'utf8', timeout: 5000 },
      )
      const n = Number(out.trim())
      return Number.isFinite(n) ? n : -1
    } catch {
      return -1
    }
  }

  const reasonToSkip = () => {
    const d = new Date()
    if (d.getDay() === 0 || d.getDay() === 6) return 'weekend'
    if (existsSync(stamp) && readFileSync(stamp, 'utf8').trim() === today()) return 'already refreshed today'
    if (!existsSync(join(kit, 'token.txt'))) return 'no token in the kit'
    try {
      const cfg = JSON.parse(readFileSync(join(kit, 'config.json'), 'utf8'))
      if (cfg.auto_refresh === false) return 'auto_refresh disabled in config.json'
    } catch {
      /* no config: carry on */
    }
    if (process.uptime() < 600) return 'DSH open for less than 10 minutes'
    if (existsSync(lock)) return 'another refresh is running'
    const idle = idleSeconds()
    if (idle >= 0 && idle < 120 && process.uptime() < 5400) return `user active (${idle}s idle)`
    return null
  }

  const tick = () => {
    const skip = reasonToSkip()
    if (skip) return
    try {
      mkdirSync(lock)
    } catch {
      return
    }
    log('refresh start')
    execFile(PY, ['tools/collect.py'], { cwd: kit, timeout: 30 * 60 * 1000 }, (err) => {
      if (err) {
        log(`collect failed: ${err.message}`)
        rmSync(lock, { recursive: true, force: true })
        return
      }
      execFile(PY, ['tools/render_radar.py'], { cwd: kit, timeout: 15 * 60 * 1000 }, (err2) => {
        if (err2) log(`render failed: ${err2.message}`)
        else {
          writeFileSync(stamp, today())
          log('refresh done')
        }
        rmSync(lock, { recursive: true, force: true })
      })
    })
  }

  log(`auto refresh armed (kit ${kit})`)
  const timer = setInterval(tick, 5 * 60 * 1000)
  const first = setTimeout(tick, 60 * 1000)
  return () => {
    clearInterval(timer)
    clearTimeout(first)
  }
}
