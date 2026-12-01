use acm_cube::{frames, measurement, replay, routes, selection, solver, State};
use std::panic::{catch_unwind, UnwindSafe};

#[track_caller]
fn expect_panic<T>(message: &str, call: impl FnOnce() -> T + UnwindSafe) {
    let payload = catch_unwind(call).err().expect("accepted illegal state");
    let actual = payload
        .downcast_ref::<String>()
        .map(String::as_str)
        .or_else(|| payload.downcast_ref::<&str>().copied());
    assert_eq!(actual, Some(message));
}

#[track_caller]
fn expect_error<T, E: AsRef<str>>(reason: &str, result: Result<T, E>) {
    let error = result.err().expect("accepted illegal state");
    assert_eq!(error.as_ref(), reason);
}

fn rejected(state: State, reason: &str) {
    let phases = (Vec::new(), Vec::new());
    expect_error(reason, state.validate());
    expect_error(reason, solver::solve_corners(state, true));
    expect_error(reason, routes::edge_routes(state, true, 1));
    expect_error(reason, replay::verified_traces(state, &phases.0, &phases.1));
    expect_error(reason, measurement::measure(state, &phases));
    expect_error(reason, measurement::measure_routes(state));
    expect_error(reason, measurement::route_case(state));

    let message = format!("illegal cube state: {reason}");
    expect_panic(&message, || solver::solve(state, true));
    expect_panic(&message, || frames::best_frame_solution(state));
    expect_panic(&message, || frames::solve_frames(state));
    expect_panic(&message, || selection::finalists(state, &phases.0));
    expect_panic(&message, || selection::compare(state, true));
    expect_panic(&message, || selection::solve_selected(state, false));
    expect_panic(&message, || selection::compare_routes(state));
}

fn illegal_permutations<const N: usize>(field: fn(&mut State) -> &mut [u8; N], reason: &str) {
    for slot in 0..N {
        // Each other piece produces one duplicate. N is the first invalid ID.
        for piece in (0..=N).filter(|&piece| piece != slot) {
            let mut state = State::SOLVED;
            field(&mut state)[slot] = piece as u8;
            rejected(state, reason);
        }
        for other in 0..slot {
            let mut state = State::SOLVED;
            field(&mut state).swap(slot, other);
            rejected(state, "permutation parities disagree");
        }
    }
}

fn illegal_orientations<const N: usize>(
    field: fn(&mut State) -> &mut [u8; N],
    modulus: u8,
    reason: &str,
) {
    for slot in 0..N {
        // The nonzero residues violate the sum. The modulus violates only the range.
        for value in 1..=modulus {
            let mut state = State::SOLVED;
            field(&mut state)[slot] = value;
            rejected(state, reason);
        }
    }
}

#[test]
fn public_entry_points_reject_minimally_illegal_states() {
    illegal_permutations(|s| &mut s.cp, "invalid corner permutation");
    illegal_permutations(|s| &mut s.ep, "invalid edge permutation");
    illegal_orientations(|s| &mut s.co, 3, "invalid corner twists");
    illegal_orientations(|s| &mut s.eo, 2, "invalid edge flips");
}
