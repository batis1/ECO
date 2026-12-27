use archive_triage_baseline::{aggregate, ErrBox, Feature};
use serde_json::{json,Value};
use std::{env, io, process::{Command, Stdio}, time::{Duration,Instant}};
fn main() -> Result<(), ErrBox> {
    let list: Vec<Value> = serde_json::from_str(&env::args().nth(1).ok_or("expected JSON feature list")?)?;
    let predicates=list.iter().map(Feature::parse).collect::<Result<Vec<_>,_>>()?;
    let start=Instant::now();
    let args:Vec<_>=env::args_os().skip(2).collect();
    if args.is_empty() {
        let counts=aggregate(io::stdin().lock(), &predicates)?;
        println!("{}",json!({"counts":counts,"reduce_ns":start.elapsed().as_nanos() as u64}));
    } else {
        let mut child=Command::new(&args[0]).args(&args[1..]).stdout(Stdio::piped()).spawn()?;
        let spawned=start.elapsed();
        let result=aggregate(io::BufReader::new(child.stdout.take().ok_or("missing stdout")?), &predicates);
        if result.is_err() {let _=child.kill();}
        if !child.wait()?.success(){return Err("partial CLP output discarded".into());}
        let ns=|d:Duration|d.as_nanos() as u64;
        println!("{}",json!({"counts":result?,"spawn_return_ns":ns(spawned),
            "overlapped_clp_and_reducer_ns":ns(start.elapsed()-spawned)}));
    }
    Ok(())
}
