//! Internal protocol v1. The Game Hub Python entry point owns file selection and cleanup.
//! Read only the already-selected CSVs, in order; stdout is a single numeric summary, never paths.
//! Noncanonical text and resource limits request the original reader rather than approximating.
use std::ffi::OsStr;
use std::fs::File;
use std::io::{BufRead, BufReader, Read};
use std::process::ExitCode;

const MAX_SAMPLES: usize = 8 * 1024 * 1024;
const MAX_LINE: u64 = 64 * 1024;
const MAX_BYTES_PER_LOG: u64 = 256 * 1024 * 1024;
const MAX_LOGS: usize = 64;

#[derive(Default)]
struct Times {
    values: Vec<f64>,
    sum: f64,
    correction: f64,
}

impl Times {
    fn add(&mut self, value: f64) -> Result<(), ()> {
        if self.values.len() >= MAX_SAMPLES {
            return Err(());
        }
        self.values.push(value);
        // Both straight and compensated totals cross the protocol. Python does the final
        // rounding, using its reference path if the choice of summation would matter.
        let next = self.sum + value;
        self.correction += if self.sum >= value {
            (self.sum - next) + value
        } else {
            (value - next) + self.sum
        };
        self.sum = next;
        Ok(())
    }

    fn summary(&mut self) -> (usize, f64, f64, f64) {
        let n = self.values.len();
        let slow = if n < 10 {
            0.0
        } else {
            // Exactly the rank used by Python's sorted(times)[int(n * .99)]. All are finite.
            let at = ((n as f64 * 0.99) as usize).min(n - 1);
            let (_, slow, _) = self
                .values
                .select_nth_unstable_by(at, |a, b| a.total_cmp(b));
            *slow
        };
        (n, self.sum, self.sum + self.correction, slow)
    }
}

fn parse_log<R: BufRead>(mut reader: R, times: &mut Times) -> Result<(), ()> {
    let mut line = Vec::new();
    let mut header = None;
    let mut bytes = 0u64;
    loop {
        line.clear();
        let count = reader
            .by_ref()
            .take(MAX_LINE + 1)
            .read_until(b'\n', &mut line)
            .map_err(|_| ())?;
        if count == 0 {
            return Ok(());
        }
        bytes += count as u64;
        if count as u64 > MAX_LINE || bytes > MAX_BYTES_PER_LOG {
            return Err(());
        }
        // Python splitlines()/float() also accept uncommon Unicode delimiters and digits.
        // Defer those, lone CRs, odd controls and non-UTF-8 rather than interpreting them differently.
        if line.last() == Some(&b'\n') {
            line.pop();
            if line.last() == Some(&b'\r') {
                line.pop();
            }
        }
        if !line
            .iter()
            .all(|b| b.is_ascii_graphic() || *b == b' ' || *b == b'\t')
        {
            return Err(());
        }
        let row = std::str::from_utf8(&line).map_err(|_| ())?;
        let Some((index, width)) = header else {
            let text = row.trim();
            if text.starts_with("fps,frametime") {
                let mut columns = text.split(',');
                let index = columns.position(|name| name == "frametime").ok_or(())?;
                header = Some((index, index + 1 + columns.count()));
            }
            continue;
        };
        let mut cells = row.split(',');
        let Some(cell) = cells.nth(index) else {
            continue;
        };
        if width > index + 1 && cells.nth(width - index - 2).is_none() {
            continue;
        }
        // Python alone handles underscores in numeric literals. Malformed ordinary ASCII
        // (e.g. "N/A"), infinity, NaN and out-of-range values are omitted by both readers.
        if cell.contains('_') {
            return Err(());
        }
        if let Ok(value) = cell.trim().parse::<f64>() {
            if value > 0.0 && value < 2000.0 {
                times.add(value)?;
            }
        }
    }
}

fn run() -> Result<(), ()> {
    let mut args = std::env::args_os().skip(1);
    if args.next().as_deref() != Some(OsStr::new("--summary-v1")) {
        return Err(());
    }
    let mut times = Times::default();
    for (i, arg) in args.enumerate() {
        if i >= MAX_LOGS {
            return Err(());
        }
        let fd: i32 = arg.to_str().ok_or(())?.parse().map_err(|_| ())?;
        if fd < 3 {
            return Err(());
        }
        // Reopening an inherited regular FD does not resolve or trust its original filename.
        let path = format!("/proc/self/fd/{fd}");
        let info = std::fs::metadata(&path).map_err(|_| ())?;
        if !info.is_file() || info.len() > MAX_BYTES_PER_LOG {
            return Err(());
        }
        let file = File::open(path).map_err(|_| ())?;
        parse_log(BufReader::new(file), &mut times)?;
    }
    let (n, sum, corrected, slow) = times.summary();
    println!("1 {n} {sum:e} {corrected:e} {slow:e}");
    Ok(())
}

fn main() -> ExitCode {
    if run().is_ok() {
        ExitCode::SUCCESS
    } else {
        ExitCode::from(3)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn filters_and_ranks_across_independent_headers() {
        let mut times = Times::default();
        parse_log(
            &b"meta\r\nfps,frametime,a\r\n100,10,ok\n1,55\n1,NaN,x\n1,0,x\n1,2000,x\n"[..],
            &mut times,
        )
        .unwrap();
        parse_log(
            &b"1,100,oops\nfps,frametime\n1,4\n1,4\n1,4\n1,4\n1,4\n1,4\n1,4\n1,4\n1,4"[..],
            &mut times,
        )
        .unwrap();
        assert_eq!(times.summary(), (10, 46., 46., 10.));
    }

    #[test]
    fn fallback_for_noncanonical_input_and_oversized_lines() {
        for input in [
            "fps,frametimex\n",
            "fps,frametime\n1,1_0\n",
            "fps,frametime\n1,２\n",
            "fps,frametime\r1,8\r",
        ] {
            assert!(parse_log(input.as_bytes(), &mut Times::default()).is_err());
        }
        assert!(parse_log(
            vec![b'x'; MAX_LINE as usize + 1].as_slice(),
            &mut Times::default()
        )
        .is_err());
    }
}
