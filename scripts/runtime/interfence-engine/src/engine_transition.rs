//! Engine transition coordinator.
//!
//! The native app can reach more than one local engine stack, and only one may
//! hold a model at a time. A transition is therefore an ordered, owned
//! operation: classify the peer from a fresh probe, require an explicit
//! identity-bound confirmation before stopping it, prove its retirement, then
//! start the target exactly once.
//!
//! This module is pure policy. It performs no process, port, file or network
//! access of its own; [`Ports`] is implemented by the main wiring with the
//! app's existing authenticated controller calls and owned launchers. That
//! keeps the refusal and ordering rules testable without touching a live
//! service.
//!
//! Integration contract for the main/ui author:
//! - implement [`Ports`] over the existing controller API and owned launchers;
//!   `probe` must never start, stop or load anything, and `Available` must be
//!   backed by real ownership and memory-release evidence, never by a timeout
//!   or an assumed process exit;
//! - [`TargetReadiness`] must describe the target at the moment the transition
//!   runs, under the app's global serialized adapter execution: never pass a
//!   stale snapshot or run two transitions concurrently;
//! - on [`Outcome::ConfirmationRequired`], show a dialog naming that exact peer
//!   and construct [`PeerConfirmation`] only when the user accepts it;
//! - run [`run`] on the existing worker thread and deliver the [`Outcome`] as an
//!   event, like the other app actions.

/// Opaque engine identity. The coordinator compares it but never interprets it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct EngineIdentity {
    pub id: String,
    pub label: String,
}

impl EngineIdentity {
    pub fn new(id: impl Into<String>, label: impl Into<String>) -> Self {
        Self { id: id.into(), label: label.into() }
    }
}

/// What the caller has already established about the target.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct TargetReadiness {
    /// The target adapter or launcher is installed.
    pub adapter_installed: bool,
    /// The target credential is available to this process.
    pub key_known: bool,
}

impl TargetReadiness {
    pub const READY: Self = Self { adapter_installed: true, key_known: true };

    fn check(self) -> Result<(), Refusal> {
        if !self.adapter_installed {
            Err(Refusal::TargetAdapterMissing)
        } else if !self.key_known {
            Err(Refusal::TargetKeyUnknown)
        } else {
            Ok(())
        }
    }
}

/// One fresh observation of an engine endpoint.
///
/// A snapshot is never reused: the caller obtains each observation immediately
/// before it is needed. `Available` must mean both process retirement and
/// memory-release eligibility are proven, not merely that a process exited.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Observation {
    /// Proven stopped: nothing owned remains and its memory is available.
    Available,
    /// Answering and identified as exactly this engine.
    Active(EngineIdentity),
    /// Answering as a different owner. This coordinator never stops it.
    Foreign(EngineIdentity),
    /// Answering but refusing the probe (identity or credential).
    Refused(String),
    /// Retirement or memory release is not yet proven.
    Retiring,
    /// No usable answer: unreachable, timed out or ambiguous.
    Unknown,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Operation {
    Start,
    Restart,
}

/// A requested transition. `target` is the engine to run; `peer` is the other
/// engine that must not keep the shared memory.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Request {
    pub target: EngineIdentity,
    pub peer: EngineIdentity,
    pub operation: Operation,
    pub readiness: TargetReadiness,
    /// Present only after the user confirmed this exact peer identity.
    pub confirmation: Option<PeerConfirmation>,
}

impl Request {
    pub fn start(target: EngineIdentity, peer: EngineIdentity, readiness: TargetReadiness) -> Self {
        Self { target, peer, operation: Operation::Start, readiness, confirmation: None }
    }

    pub fn restart(target: EngineIdentity, peer: EngineIdentity, readiness: TargetReadiness) -> Self {
        Self { target, peer, operation: Operation::Restart, readiness, confirmation: None }
    }
}

/// Explicit user confirmation, bound to the exact peer identity shown to the user.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PeerConfirmation {
    pub identity: EngineIdentity,
}

impl PeerConfirmation {
    /// Only the UI creates this, after the user accepts a dialog naming `identity`.
    pub fn new(identity: EngineIdentity) -> Self {
        Self { identity }
    }
}

/// The only side effects a transition may perform, in order.
pub trait Ports {
    /// Fresh, read-only observation of one engine. Never starts, stops or loads.
    fn probe(&mut self, engine: &EngineIdentity) -> Observation;
    /// Stop exactly this owned engine. The implementation must verify
    /// ownership itself and must never kill an unowned process.
    fn stop_owned(&mut self, engine: &EngineIdentity) -> StopOutcome;
    /// Start or load the target once. No internal retry or fallback.
    fn start(&mut self, engine: &EngineIdentity) -> Result<(), String>;
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum StopOutcome {
    Stopped,
    /// Ownership or identity was not proven; nothing was stopped.
    Refused(String),
    Failed(String),
}

/// Read-only decision for the current observations.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Plan {
    /// The target is already running; nothing may be started.
    AlreadyRunning,
    /// Peer confirmed (or absent); proceed with these retirements.
    Proceed { retire_target: bool, retire_peer: bool },
    /// The active peer needs an explicit confirmation for this identity.
    ConfirmPeer(EngineIdentity),
    Refuse(Refusal),
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Refusal {
    TargetAdapterMissing,
    TargetKeyUnknown,
    TargetNotStartable(Observation),
    /// The target is already running while the peer is not proven available.
    TargetAlreadyRunning { peer: Observation },
    PeerNotSettled(Observation),
    ConfirmationMismatch { confirmed: EngineIdentity, peer: EngineIdentity },
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Failure {
    StopRefused { engine: EngineIdentity, reason: String },
    StopFailed { engine: EngineIdentity, reason: String },
    RetirementNotProven { engine: EngineIdentity, observed: Observation },
    /// The target changed or became active after the peer was settled.
    TargetNotSettled { engine: EngineIdentity, observed: Observation },
    StartFailed { engine: EngineIdentity, reason: String },
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Outcome {
    /// Target already active; nothing was stopped or started.
    AlreadyRunning,
    /// Target started; the peer was already available.
    Started,
    /// The peer is settled and the target started.
    Switched { peer: EngineIdentity },
    /// Target was retired and started again.
    Restarted,
    /// An active peer needs an explicit, identity-bound confirmation first.
    ConfirmationRequired { peer: EngineIdentity },
    Refused(Refusal),
    Failed(Failure),
}

/// Decide without side effects, using fresh observations supplied by the caller.
pub fn plan(request: &Request, target: &Observation, peer: &Observation) -> Plan {
    if let Err(refusal) = request.readiness.check() {
        return Plan::Refuse(refusal);
    }

    let target_running = match target {
        Observation::Available => false,
        Observation::Active(identity) if identity == &request.target => true,
        other => return Plan::Refuse(Refusal::TargetNotStartable(other.clone())),
    };

    // Classify the peer before offering AlreadyRunning: an active target must
    // never hide a foreign, unknown or conflicting peer.
    let retire_peer = match peer {
        Observation::Available => false,
        other if target_running && request.operation == Operation::Start => {
            return Plan::Refuse(Refusal::TargetAlreadyRunning { peer: other.clone() })
        }
        Observation::Active(identity) if identity == &request.peer => match &request.confirmation {
            None => return Plan::ConfirmPeer(identity.clone()),
            Some(confirmation) if confirmation.identity != *identity => {
                return Plan::Refuse(Refusal::ConfirmationMismatch {
                    confirmed: confirmation.identity.clone(),
                    peer: identity.clone(),
                })
            }
            Some(_) => true,
        },
        other => return Plan::Refuse(Refusal::PeerNotSettled(other.clone())),
    };

    if target_running && request.operation == Operation::Start {
        return Plan::AlreadyRunning;
    }

    Plan::Proceed { retire_target: target_running, retire_peer }
}

/// Run one transition. Every probe is fresh, each stop is attempted once and
/// the target is started at most once; a failure is returned, never retried.
pub fn run<P: Ports>(ports: &mut P, request: &Request) -> Outcome {
    if let Err(refusal) = request.readiness.check() {
        return Outcome::Refused(refusal);
    }
    let target = ports.probe(&request.target);
    let peer = ports.probe(&request.peer);
    let (retire_target, retire_peer) = match plan(request, &target, &peer) {
        Plan::AlreadyRunning => return Outcome::AlreadyRunning,
        Plan::ConfirmPeer(peer) => return Outcome::ConfirmationRequired { peer },
        Plan::Refuse(refusal) => return Outcome::Refused(refusal),
        Plan::Proceed { retire_target, retire_peer } => (retire_target, retire_peer),
    };

    if retire_target {
        if let Err(failure) = retire(ports, &request.target) {
            return Outcome::Failed(failure);
        }
    }
    if retire_peer {
        if let Err(failure) = retire(ports, &request.peer) {
            return Outcome::Failed(failure);
        }
    }

    // Recheck immediately before start: a peer retirement may have taken time,
    // and another copy (or a foreign owner) must never be launched over.
    match ports.probe(&request.target) {
        Observation::Available => {}
        observed => {
            return Outcome::Failed(Failure::TargetNotSettled {
                engine: request.target.clone(),
                observed,
            })
        }
    }

    match ports.start(&request.target) {
        Ok(()) if retire_target => Outcome::Restarted,
        Ok(()) if retire_peer => Outcome::Switched { peer: request.peer.clone() },
        Ok(()) => Outcome::Started,
        Err(reason) => Outcome::Failed(Failure::StartFailed { engine: request.target.clone(), reason }),
    }
}

/// Retire one engine: re-probe immediately before the stop, stop only an exact
/// owned match, then require a fresh probe to prove retirement and memory release.
fn retire<P: Ports>(ports: &mut P, engine: &EngineIdentity) -> Result<(), Failure> {
    match ports.probe(engine) {
        Observation::Available => return Ok(()),
        Observation::Active(identity) if identity == *engine => {}
        observed => return Err(Failure::RetirementNotProven { engine: engine.clone(), observed }),
    }
    match ports.stop_owned(engine) {
        StopOutcome::Stopped => {}
        StopOutcome::Refused(reason) => {
            return Err(Failure::StopRefused { engine: engine.clone(), reason })
        }
        StopOutcome::Failed(reason) => {
            return Err(Failure::StopFailed { engine: engine.clone(), reason })
        }
    }
    match ports.probe(engine) {
        Observation::Available => Ok(()),
        observed => Err(Failure::RetirementNotProven { engine: engine.clone(), observed }),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::{HashMap, VecDeque};

    #[derive(Clone, Debug, PartialEq, Eq)]
    enum Call {
        Probe(String),
        Stop(String),
        Start(String),
    }

    #[derive(Default)]
    struct Fake {
        probes: HashMap<String, VecDeque<Observation>>,
        stops: HashMap<String, VecDeque<StopOutcome>>,
        starts: HashMap<String, VecDeque<Result<(), String>>>,
        calls: Vec<Call>,
    }

    impl Fake {
        fn probe(mut self, engine: &EngineIdentity, observation: Observation) -> Self {
            self.probes.entry(engine.id.clone()).or_default().push_back(observation);
            self
        }

        fn stop(mut self, engine: &EngineIdentity, outcome: StopOutcome) -> Self {
            self.stops.entry(engine.id.clone()).or_default().push_back(outcome);
            self
        }

        fn start(mut self, engine: &EngineIdentity, outcome: Result<(), String>) -> Self {
            self.starts.entry(engine.id.clone()).or_default().push_back(outcome);
            self
        }

        fn count(&self, wanted: fn(&Call) -> bool) -> usize {
            self.calls.iter().filter(|call| wanted(call)).count()
        }
    }

    impl Ports for Fake {
        fn probe(&mut self, engine: &EngineIdentity) -> Observation {
            self.calls.push(Call::Probe(engine.id.clone()));
            self.probes
                .get_mut(&engine.id)
                .and_then(|queue| queue.pop_front())
                .expect("unexpected probe")
        }

        fn stop_owned(&mut self, engine: &EngineIdentity) -> StopOutcome {
            self.calls.push(Call::Stop(engine.id.clone()));
            self.stops
                .get_mut(&engine.id)
                .and_then(|queue| queue.pop_front())
                .expect("unexpected stop")
        }

        fn start(&mut self, engine: &EngineIdentity) -> Result<(), String> {
            self.calls.push(Call::Start(engine.id.clone()));
            self.starts
                .get_mut(&engine.id)
                .and_then(|queue| queue.pop_front())
                .expect("unexpected start")
        }
    }

    fn alpha() -> EngineIdentity {
        EngineIdentity::new("alpha", "Alpha engine")
    }

    fn beta() -> EngineIdentity {
        EngineIdentity::new("beta", "Beta engine")
    }

    fn confirmed(request: Request) -> Request {
        Request { confirmation: Some(PeerConfirmation::new(request.peer.clone())), ..request }
    }

    #[test]
    fn readiness_is_checked_before_any_probe() {
        let mut fake = Fake::default();
        let mut request = Request::start(
            alpha(),
            beta(),
            TargetReadiness { adapter_installed: false, key_known: true },
        );
        assert_eq!(run(&mut fake, &request), Outcome::Refused(Refusal::TargetAdapterMissing));

        request.readiness = TargetReadiness { adapter_installed: true, key_known: false };
        assert_eq!(run(&mut fake, &request), Outcome::Refused(Refusal::TargetKeyUnknown));
        assert!(fake.calls.is_empty());
    }

    #[test]
    fn only_a_proven_available_peer_is_started_without_confirmation() {
        for observation in [
            Observation::Unknown,
            Observation::Retiring,
            Observation::Foreign(beta()),
            Observation::Refused("401".into()),
            Observation::Active(EngineIdentity::new("gamma", "Other")),
        ] {
            let mut fake = Fake::default()
                .probe(&alpha(), Observation::Available)
                .probe(&beta(), observation.clone());
            let outcome = run(&mut fake, &Request::start(alpha(), beta(), TargetReadiness::READY));
            assert_eq!(outcome, Outcome::Refused(Refusal::PeerNotSettled(observation)));
            assert_eq!(fake.count(|call| matches!(call, Call::Stop(_) | Call::Start(_))), 0);
        }
    }

    #[test]
    fn active_peer_requires_confirmation_bound_to_its_exact_identity() {
        let request = Request::start(alpha(), beta(), TargetReadiness::READY);
        let mut fake =
            Fake::default().probe(&alpha(), Observation::Available).probe(&beta(), Observation::Active(beta()));
        assert_eq!(run(&mut fake, &request), Outcome::ConfirmationRequired { peer: beta() });
        assert_eq!(fake.calls, vec![Call::Probe(alpha().id), Call::Probe(beta().id)]);

        let mut wrong = request.clone();
        wrong.confirmation = Some(PeerConfirmation::new(EngineIdentity::new("gamma", "Other")));
        let mut fake =
            Fake::default().probe(&alpha(), Observation::Available).probe(&beta(), Observation::Active(beta()));
        assert_eq!(
            run(&mut fake, &wrong),
            Outcome::Refused(Refusal::ConfirmationMismatch {
                confirmed: EngineIdentity::new("gamma", "Other"),
                peer: beta(),
            })
        );
        assert_eq!(fake.count(|call| matches!(call, Call::Stop(_) | Call::Start(_))), 0);
    }

    #[test]
    fn confirmed_peer_is_stopped_reprobed_and_only_then_is_target_started() {
        let request = confirmed(Request::start(alpha(), beta(), TargetReadiness::READY));
        let mut fake = Fake::default()
            .probe(&alpha(), Observation::Available)
            .probe(&beta(), Observation::Active(beta()))
            .probe(&beta(), Observation::Active(beta()))
            .stop(&beta(), StopOutcome::Stopped)
            .probe(&beta(), Observation::Available)
            .probe(&alpha(), Observation::Available)
            .start(&alpha(), Ok(()));
        assert_eq!(run(&mut fake, &request), Outcome::Switched { peer: beta() });
        assert_eq!(
            fake.calls,
            vec![
                Call::Probe(alpha().id),
                Call::Probe(beta().id),
                Call::Probe(beta().id),
                Call::Stop(beta().id),
                Call::Probe(beta().id),
                Call::Probe(alpha().id),
                Call::Start(alpha().id),
            ]
        );
    }

    #[test]
    fn a_refused_or_failed_stop_is_not_retried_and_never_starts() {
        for stop in [StopOutcome::Refused("ownership not proven".into()), StopOutcome::Failed("exit".into())] {
            let request = confirmed(Request::start(alpha(), beta(), TargetReadiness::READY));
            let mut fake = Fake::default()
                .probe(&alpha(), Observation::Available)
                .probe(&beta(), Observation::Active(beta()))
                .probe(&beta(), Observation::Active(beta()))
                .stop(&beta(), stop.clone());
            match (&stop, run(&mut fake, &request)) {
                (StopOutcome::Refused(expected), Outcome::Failed(Failure::StopRefused { reason, .. })) => {
                    assert_eq!(expected, &reason)
                }
                (StopOutcome::Failed(expected), Outcome::Failed(Failure::StopFailed { reason, .. })) => {
                    assert_eq!(expected, &reason)
                }
                (_, outcome) => panic!("unexpected outcome {outcome:?}"),
            }
            assert_eq!(fake.count(|call| matches!(call, Call::Stop(_))), 1);
            assert_eq!(fake.count(|call| matches!(call, Call::Start(_))), 0);
        }
    }

    #[test]
    fn retirement_must_be_proven_by_a_fresh_probe_before_start() {
        for observed in [Observation::Active(beta()), Observation::Retiring, Observation::Unknown] {
            let request = confirmed(Request::start(alpha(), beta(), TargetReadiness::READY));
            let mut fake = Fake::default()
                .probe(&alpha(), Observation::Available)
                .probe(&beta(), Observation::Active(beta()))
                .probe(&beta(), Observation::Active(beta()))
                .stop(&beta(), StopOutcome::Stopped)
                .probe(&beta(), observed.clone());
            assert_eq!(
                run(&mut fake, &request),
                Outcome::Failed(Failure::RetirementNotProven { engine: beta(), observed })
            );
            assert_eq!(fake.count(|call| matches!(call, Call::Start(_))), 0);
        }
    }

    #[test]
    fn a_peer_that_changes_identity_before_stop_is_not_stopped() {
        let request = confirmed(Request::start(alpha(), beta(), TargetReadiness::READY));
        let changed = EngineIdentity::new("gamma", "Other");
        let mut fake = Fake::default()
            .probe(&alpha(), Observation::Available)
            .probe(&beta(), Observation::Active(beta()))
            .probe(&beta(), Observation::Active(changed.clone()));
        assert_eq!(
            run(&mut fake, &request),
            Outcome::Failed(Failure::RetirementNotProven {
                engine: beta(),
                observed: Observation::Active(changed),
            })
        );
        assert_eq!(fake.count(|call| matches!(call, Call::Stop(_) | Call::Start(_))), 0);
    }

    #[test]
    fn start_failure_is_not_retried_or_fallen_back() {
        let mut fake = Fake::default()
            .probe(&alpha(), Observation::Available)
            .probe(&beta(), Observation::Available)
            .probe(&alpha(), Observation::Available)
            .start(&alpha(), Err("launcher refused".into()));
        assert_eq!(
            run(&mut fake, &Request::start(alpha(), beta(), TargetReadiness::READY)),
            Outcome::Failed(Failure::StartFailed { engine: alpha(), reason: "launcher refused".into() })
        );
        assert_eq!(fake.count(|call| matches!(call, Call::Start(_))), 1);
        assert_eq!(fake.count(|call| matches!(call, Call::Stop(_))), 0);
    }

    #[test]
    fn start_never_launches_a_second_copy() {
        let mut fake =
            Fake::default().probe(&alpha(), Observation::Active(alpha())).probe(&beta(), Observation::Available);
        assert_eq!(
            run(&mut fake, &Request::start(alpha(), beta(), TargetReadiness::READY)),
            Outcome::AlreadyRunning
        );
        assert_eq!(fake.count(|call| matches!(call, Call::Stop(_) | Call::Start(_))), 0);
    }

    #[test]
    fn an_active_target_does_not_hide_an_unsettled_peer() {
        for observation in [
            Observation::Unknown,
            Observation::Retiring,
            Observation::Foreign(beta()),
            Observation::Refused("401".into()),
            Observation::Active(beta()),
        ] {
            let mut fake = Fake::default()
                .probe(&alpha(), Observation::Active(alpha()))
                .probe(&beta(), observation.clone());
            assert_eq!(
                run(&mut fake, &Request::start(alpha(), beta(), TargetReadiness::READY)),
                Outcome::Refused(Refusal::TargetAlreadyRunning { peer: observation })
            );
            assert_eq!(fake.count(|call| matches!(call, Call::Stop(_) | Call::Start(_))), 0);
        }

        let mut fake =
            Fake::default().probe(&alpha(), Observation::Active(alpha())).probe(&beta(), Observation::Available);
        assert_eq!(
            run(&mut fake, &Request::start(alpha(), beta(), TargetReadiness::READY)),
            Outcome::AlreadyRunning
        );
        assert_eq!(fake.count(|call| matches!(call, Call::Stop(_) | Call::Start(_))), 0);
    }

    #[test]
    fn target_that_became_active_after_peer_retirement_is_not_started() {
        for observed in [
            Observation::Active(alpha()),
            Observation::Foreign(beta()),
            Observation::Unknown,
            Observation::Retiring,
        ] {
            let request = confirmed(Request::start(alpha(), beta(), TargetReadiness::READY));
            let mut fake = Fake::default()
                .probe(&alpha(), Observation::Available)
                .probe(&beta(), Observation::Active(beta()))
                .probe(&beta(), Observation::Active(beta()))
                .stop(&beta(), StopOutcome::Stopped)
                .probe(&beta(), Observation::Available)
                .probe(&alpha(), observed.clone());
            assert_eq!(
                run(&mut fake, &request),
                Outcome::Failed(Failure::TargetNotSettled { engine: alpha(), observed })
            );
            assert_eq!(fake.count(|call| matches!(call, Call::Start(_))), 0);
        }
    }

    #[test]
    fn restart_retires_the_running_copy_before_starting_it_again() {
        let mut fake = Fake::default()
            .probe(&alpha(), Observation::Active(alpha()))
            .probe(&beta(), Observation::Available)
            .probe(&alpha(), Observation::Active(alpha()))
            .stop(&alpha(), StopOutcome::Stopped)
            .probe(&alpha(), Observation::Available)
            .probe(&alpha(), Observation::Available)
            .start(&alpha(), Ok(()));
        assert_eq!(run(&mut fake, &Request::restart(alpha(), beta(), TargetReadiness::READY)), Outcome::Restarted);
        assert_eq!(
            fake.calls,
            vec![
                Call::Probe(alpha().id),
                Call::Probe(beta().id),
                Call::Probe(alpha().id),
                Call::Stop(alpha().id),
                Call::Probe(alpha().id),
                Call::Probe(alpha().id),
                Call::Start(alpha().id),
            ]
        );
    }

    #[test]
    fn restart_with_no_running_copy_starts_exactly_once() {
        let mut fake = Fake::default()
            .probe(&alpha(), Observation::Available)
            .probe(&beta(), Observation::Available)
            .probe(&alpha(), Observation::Available)
            .start(&alpha(), Ok(()));
        assert_eq!(run(&mut fake, &Request::restart(alpha(), beta(), TargetReadiness::READY)), Outcome::Started);
        assert_eq!(fake.count(|call| matches!(call, Call::Start(_))), 1);
        assert_eq!(fake.count(|call| matches!(call, Call::Stop(_))), 0);
    }

    #[test]
    fn restart_asks_for_peer_confirmation_before_stopping_anything() {
        let mut fake =
            Fake::default().probe(&alpha(), Observation::Active(alpha())).probe(&beta(), Observation::Active(beta()));
        assert_eq!(
            run(&mut fake, &Request::restart(alpha(), beta(), TargetReadiness::READY)),
            Outcome::ConfirmationRequired { peer: beta() }
        );
        assert_eq!(fake.count(|call| matches!(call, Call::Stop(_) | Call::Start(_))), 0);
    }

    #[test]
    fn plan_is_read_only_and_names_the_exact_peer_to_confirm() {
        let request = Request::start(alpha(), beta(), TargetReadiness::READY);
        assert_eq!(
            plan(&request, &Observation::Available, &Observation::Active(beta())),
            Plan::ConfirmPeer(beta())
        );
        assert_eq!(
            plan(&request, &Observation::Active(alpha()), &Observation::Available),
            Plan::AlreadyRunning
        );
        assert_eq!(
            plan(&request, &Observation::Active(alpha()), &Observation::Foreign(beta())),
            Plan::Refuse(Refusal::TargetAlreadyRunning { peer: Observation::Foreign(beta()) })
        );
        assert_eq!(
            plan(&request, &Observation::Available, &Observation::Foreign(beta())),
            Plan::Refuse(Refusal::PeerNotSettled(Observation::Foreign(beta())))
        );
    }
}
