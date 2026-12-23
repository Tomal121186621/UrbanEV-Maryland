package se.urbanEV.planning;

import org.matsim.api.core.v01.Coord;
import org.matsim.api.core.v01.Id;
import org.matsim.api.core.v01.Scenario;
import org.matsim.api.core.v01.network.Node;
import org.matsim.api.core.v01.population.Activity;
import org.matsim.api.core.v01.population.Person;
import org.matsim.api.core.v01.population.Plan;
import org.matsim.api.core.v01.population.PlanElement;
import org.matsim.api.core.v01.population.Population;
import org.matsim.api.core.v01.replanning.PlanStrategyModule;
import org.matsim.core.replanning.ReplanningContext;
import org.matsim.core.utils.collections.QuadTree;
import se.urbanEV.config.UrbanEVConfigGroup;
import se.urbanEV.infrastructure.ChargerSpecification;
import se.urbanEV.infrastructure.ChargingInfrastructureSpecification;
import se.urbanEV.scoring.ChargingBehaviourScoringEvent;
import se.urbanEV.scoring.ChargingBehaviourScoringEventHandler;

import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Random;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentLinkedQueue;

/**
 * Q-learning charging replanning for UrbanEV.
 *
 * <p><b>Motivation.</b> UrbanEV's charging choice is already a Markov decision process: a state
 * (state of charge, time, dwell, reachable chargers), an action (charge here or not, and on which
 * connector), a reward (the charging scoring terms), and an environment that steps forward (the
 * mobsim). MATSim's co-evolutionary loop is already the training loop -- iterations are episodes
 * and plan memory is a replay buffer. What is missing is a learner: the stock operator proposes a
 * uniformly random activity and a uniformly random connector, so it cannot learn that an action
 * scores badly, and it re-proposes infeasible actions indefinitely.
 *
 * <p>This module supplies the learner. One Q table is shared across all agents (parameter sharing),
 * with agent heterogeneity entering through the state rather than through separate policies -- so
 * experience from 37k agents trains one policy, and inference is a table lookup.
 *
 * <p><b>Loop mapping.</b>
 * <ul>
 *   <li>mobsim -- {@link #handleEvent} records each agent's realised trajectory (SOC, walk
 *       distance, energy, connector) from the scoring events</li>
 *   <li>{@link #prepareReplanning} -- single-threaded: converts trajectories into
 *       (state, action, reward, next state) transitions and applies the Q update</li>
 *   <li>{@link #handlePlan} -- parallel, read-only on Q: acts epsilon-greedily to rewrite the
 *       plan's charging decisions</li>
 * </ul>
 * Writes and reads of Q are therefore separated by phase, which avoids the data race that affects
 * the stock module (which mutates person attributes from the event threads).
 *
 * <p><b>Honest simplifications, v1.</b> The state is discretised rather than continuous; the reward
 * reconstructs the charging scoring terms from observed quantities using the same configuration
 * parameters as {@code ChargingBehaviourScoring}, so the learner optimises MATSim's own objective
 * rather than a surrogate; and the discount applies across charging opportunities within a day, not
 * across days. Non-stationarity is real and unaddressed -- every agent learns simultaneously, so
 * each faces a moving environment. That is the central open difficulty in multi-agent RL and it is
 * not solved here; it is measured, using the churn and seed-noise diagnostics.
 */
public class QLearningChargingModule
        implements PlanStrategyModule, ChargingBehaviourScoringEventHandler {

    // ---- action space -------------------------------------------------------------------
    static final String[] ACTIONS = {null, "L2", "L2F", "DCFC", "DCFC_TESLA"};
    private static final int A_NONE = 0;

    // ---- learning hyperparameters -------------------------------------------------------
    private final double alpha;          // learning rate
    private final double gamma;          // discount across charging opportunities within a day
    private double epsilon;              // exploration rate (annealed)
    private final double epsilonDecay;
    private final double epsilonFloor;

    private static double dbl(String key, double dflt) {
        String v = System.getProperty(key);
        try { return v == null ? dflt : Double.parseDouble(v); }
        catch (NumberFormatException e) { return dflt; }
    }

    // ---- state discretisation -----------------------------------------------------------
    private static final int SOC_BANDS = 5;      // 0-20,20-40,40-60,60-80,80-100 %
    private static final int DWELL_BANDS = 4;    // <30min, <2h, <6h, longer
    private static final int ACT_KINDS = 3;      // home / work / other

    /** Q[state][action]; visit counts drive the annealed learning rate. */
    private final Map<Integer, double[]> q = new HashMap<>();
    private final Map<Integer, int[]> visits = new HashMap<>();

    private final Random random = org.matsim.core.gbl.MatsimRandom.getLocalInstance();
    private final Population population;
    private final UrbanEVConfigGroup evCfg;
    private final int searchRadius;
    private final Map<String, QuadTree<ChargerSpecification>> publicByType = new HashMap<>();

    /** Per-agent realised observations from the current mobsim, drained at replanning. */
    private final Map<Id<Person>, ConcurrentLinkedQueue<Obs>> trajectories = new ConcurrentHashMap<>();

    /** SOC actually observed at each agent's activities last iteration, for state construction. */
    private volatile Map<Id<Person>, List<Double>> lastSoc = new ConcurrentHashMap<>();

    // reward weights, read from the same config the scoring function uses
    private final double wWalk, wAnxiety, wEmpty, anxietyThreshold, wHome, betaMoney,
            costHome, costPublic;

    private int iteration = 0;

    private static final class Obs {
        final double soc, walkDist, energyKWh;
        final String chargerType;
        Obs(double soc, double walkDist, double energyKWh, String chargerType) {
            this.soc = soc; this.walkDist = walkDist;
            this.energyKWh = energyKWh; this.chargerType = chargerType;
        }
    }

    QLearningChargingModule(Scenario scenario, ChargingInfrastructureSpecification infra) {
        this.population = scenario.getPopulation();
        this.evCfg = (UrbanEVConfigGroup) scenario.getConfig().getModules().get("urban_ev");
        this.searchRadius = evCfg.getParkingSearchRadius();

        // Settable at launch (-Dql.*) so the exploration/learning sweep needs no rebuild.
        // Default epsilonDecay = 1.0 (CONSTANT epsilon): in congestion games a decayed epsilon
        // drives independent learners to degenerate converged outcomes, whereas a small constant
        // rate (0.01-0.1) supports coordination. Decay is therefore opt-in, not the default.
        this.alpha = dbl("ql.alpha", 0.2);
        this.gamma = dbl("ql.gamma", 0.9);
        this.epsilon = dbl("ql.epsilon", 0.05);
        this.epsilonDecay = dbl("ql.epsilonDecay", 1.0);
        this.epsilonFloor = dbl("ql.epsilonFloor", 0.01);

        this.wWalk = evCfg.getWalkingUtility();
        this.wAnxiety = evCfg.getRangeAnxietyUtility();
        this.wEmpty = evCfg.getEmptyBatteryUtility();
        this.anxietyThreshold = evCfg.getDefaultRangeAnxietyThreshold();
        this.wHome = evCfg.getHomeChargingUtility();
        this.betaMoney = evCfg.getBetaMoney();
        this.costHome = evCfg.getHomeChargingCost();
        this.costPublic = evCfg.getPublicChargingCost();

        double minX = Double.MAX_VALUE, minY = Double.MAX_VALUE;
        double maxX = -Double.MAX_VALUE, maxY = -Double.MAX_VALUE;
        for (Node n : scenario.getNetwork().getNodes().values()) {
            Coord c = n.getCoord();
            minX = Math.min(minX, c.getX()); minY = Math.min(minY, c.getY());
            maxX = Math.max(maxX, c.getX()); maxY = Math.max(maxY, c.getY());
        }
        final double x0 = minX, y0 = minY, x1 = maxX, y1 = maxY;
        for (ChargerSpecification ch : infra.getChargerSpecifications().values()) {
            if (!ch.getAllowedVehicles().isEmpty()) continue;   // private: owner-only
            Coord c = ch.getCoord();
            // Chargers outside the network bounding box would make QuadTree.put throw.
            if (c.getX() < x0 || c.getX() > x1 || c.getY() < y0 || c.getY() > y1) continue;
            publicByType.computeIfAbsent(ch.getChargerType(),
                    k -> new QuadTree<>(x0, y0, x1, y1)).put(c.getX(), c.getY(), ch);
        }
    }

    // ---- state encoding -----------------------------------------------------------------

    private int socBand(double soc) {
        int b = (int) (soc * SOC_BANDS);
        return Math.max(0, Math.min(SOC_BANDS - 1, b));
    }

    private static int dwellBand(double dwellS) {
        if (dwellS < 1800) return 0;
        if (dwellS < 7200) return 1;
        if (dwellS < 21600) return 2;
        return 3;
    }

    private static int actKind(String type) {
        if (type == null) return 2;
        if (type.startsWith("home")) return 0;
        if (type.startsWith("work")) return 1;
        return 2;
    }

    /** Availability bitmask over the connector types reachable from this activity. */
    private int availabilityMask(Coord coord) {
        int mask = 0;
        for (int a = 1; a < ACTIONS.length; a++) {
            QuadTree<ChargerSpecification> qt = publicByType.get(ACTIONS[a]);
            if (qt == null || coord == null) continue;
            Collection<ChargerSpecification> near =
                    qt.getDisk(coord.getX(), coord.getY(), searchRadius);
            if (!near.isEmpty()) mask |= (1 << (a - 1));
        }
        return mask;
    }

    private int encode(int socB, int dwellB, int kind, int mask, boolean privatePlug) {
        return (((socB * DWELL_BANDS + dwellB) * ACT_KINDS + kind) * 16 + mask) * 2
                + (privatePlug ? 1 : 0);
    }

    private double[] qRow(int state) {
        return q.computeIfAbsent(state, k -> new double[ACTIONS.length]);
    }

    // ---- reward -------------------------------------------------------------------------

    /**
     * Charging-attributable reward, reconstructed from observed quantities using the same
     * parameters the scoring function uses, so the learner optimises MATSim's objective.
     */
    private double reward(Obs o, boolean atHomePlug) {
        double r = 0.0;
        if (o.chargerType != null) {
            if (o.walkDist > 0) {
                r += wWalk * (1 - Math.exp(-0.005 * o.walkDist));
            }
            // Charging has a benefit as well as a cost, or the policy can only learn to abstain.
            if (atHomePlug) {
                r += wHome;
            }
            r += betaMoney * o.energyKWh * (atHomePlug ? costHome : costPublic);
        }
        if (o.soc <= 0.0) {
            r += wEmpty;
        } else if (o.soc < anxietyThreshold) {
            r += wAnxiety * (anxietyThreshold - o.soc) / anxietyThreshold;
        }
        return r;
    }

    // ---- MATSim lifecycle ---------------------------------------------------------------

    @Override
    public void handleEvent(ChargingBehaviourScoringEvent event) {
        if (event.isCostOnly()) return;
        Double soc = event.getSoc();
        if (soc == null) return;
        Double walk = event.getWalkingDistance();
        Double kwh = event.getEnergyChargedKWh();
        trajectories.computeIfAbsent(event.getPersonId(), k -> new ConcurrentLinkedQueue<>())
                .add(new Obs(soc, walk == null ? 0.0 : walk,
                        kwh == null ? 0.0 : kwh, event.getChargerType()));
    }

    @Override
    public void prepareReplanning(ReplanningContext ctx) {
        // Single-threaded phase: apply Q updates from the trajectories just observed, then
        // publish the SOC series used to build states during (parallel) plan handling.
        Map<Id<Person>, List<Double>> socs = new ConcurrentHashMap<>();
        for (Map.Entry<Id<Person>, ConcurrentLinkedQueue<Obs>> e : trajectories.entrySet()) {
            Person person = population.getPersons().get(e.getKey());
            if (person == null) continue;
            List<Obs> traj = new ArrayList<>(e.getValue());
            if (traj.isEmpty()) continue;

            List<Double> socSeries = new ArrayList<>(traj.size());
            for (Obs o : traj) socSeries.add(o.soc);
            socs.put(e.getKey(), socSeries);

            // The state must be encoded exactly as handlePlan encodes it, or Q is trained on
            // states the policy never looks up. Reconstruct it from the plan that was actually
            // executed (scoring ran on the selected plan), pairing each activity in order with
            // the observation the mobsim produced there.
            Plan executed = person.getSelectedPlan();
            if (executed == null) continue;
            List<PlanElement> els = executed.getPlanElements();
            List<Integer> states = new ArrayList<>();
            List<Integer> actions = new ArrayList<>();
            int obsIdx = 0;
            for (int i = 2; i < els.size() && obsIdx < traj.size(); i++) {
                if (!(els.get(i) instanceof Activity)) continue;
                Activity act = (Activity) els.get(i);
                Obs o = traj.get(obsIdx++);
                String base = ChangeChargingBehaviourModule.stripChargingSuffix(act.getType());
                int kind = actKind(base);
                int mask = availabilityMask(act.getCoord());
                boolean ownPlug = ownsPlugAt(person, kind);
                states.add(encode(socBand(o.soc), dwellBand(dwellSeconds(els, i)), kind, mask, ownPlug));
                actions.add(actionOf(o.chargerType));
            }

            for (int i = 0; i < states.size(); i++) {
                int s = states.get(i);
                int a = actions.get(i);
                double r = reward(traj.get(i), actions.get(i) != A_NONE && kindOf(states.get(i)) == 0);
                double future = (i + 1 < states.size())
                        ? gamma * max(qRow(states.get(i + 1)))
                        : 0.0;
                double[] row = qRow(s);
                int[] vis = visits.computeIfAbsent(s, k -> new int[ACTIONS.length]);
                vis[a]++;
                double lr = Math.max(alpha / (1 + 0.01 * vis[a]), 0.02);
                row[a] += lr * (r + future - row[a]);
            }
        }
        lastSoc = socs;
        trajectories.clear();
        epsilon = Math.max(epsilonFloor, epsilon * epsilonDecay);
        iteration++;
    }

    /** Recovers the activity-kind field from a packed state (0 = home). */
    private static int kindOf(int state) {
        return (state / 32) % ACT_KINDS;
    }

    private static double max(double[] v) {
        double m = v[0];
        for (double x : v) m = Math.max(m, x);
        return m;
    }

    private static int actionOf(String chargerType) {
        if (chargerType == null) return A_NONE;
        for (int i = 1; i < ACTIONS.length; i++) if (ACTIONS[i].equals(chargerType)) return i;
        return A_NONE;
    }

    private static boolean hasPrivatePlug(Person p) {
        Object o = p.getAttributes().getAttribute("homeChargerPower");
        try { return o != null && Double.parseDouble(o.toString()) > 0.0; }
        catch (Exception e) { return false; }
    }

    /**
     * Whether the agent owns a plug usable at this activity.
     *
     * <p>Private (allowlist-gated) chargers are excluded from the public QuadTree index, so an
     * owned plug is the ONLY way home or work charging can be proposed. Omitting the work branch
     * silently removes work charging from the action space entirely -- which is what happened in
     * the first version, and it moved work's 13.4% share onto home and public.
     */
    private static boolean ownsPlugAt(Person p, int kind) {
        if (kind == 0) return hasPrivatePlug(p);
        if (kind == 1) return ChangeChargingBehaviourModule.hasWorkCharger(p);
        return false;
    }

    @Override
    public void handlePlan(Plan plan) {
        // Read-only on Q. Rewrites the plan's charging decisions under an epsilon-greedy policy
        // restricted to actions that are feasible at that activity.
        List<PlanElement> els = plan.getPlanElements();
        Person person = plan.getPerson();
        List<Double> socs = lastSoc.get(person.getId());

        int seen = 0;
        for (int i = 2; i < els.size(); i++) {
            if (!(els.get(i) instanceof Activity)) continue;
            Activity act = (Activity) els.get(i);
            String base = ChangeChargingBehaviourModule.stripChargingSuffix(act.getType());

            double soc = (socs != null && seen < socs.size()) ? socs.get(seen) : 0.6;
            seen++;

            int kind = actKind(base);
            int mask = availabilityMask(act.getCoord());
            boolean ownPlug = ownsPlugAt(person, kind);
            if (mask == 0 && !ownPlug) {           // nothing reachable: leave untagged
                act.setType(base);
                continue;
            }
            int state = encode(socBand(soc), dwellBand(dwellSeconds(els, i)), kind, mask, ownPlug);

            int a = chooseAction(state, mask, ownPlug);
            if (a == A_NONE) {
                act.setType(base);
            } else if (ownPlug) {
                act.setType(base + ChangeChargingBehaviourModule.CHARGING_IDENTIFIER);
            } else {
                act.setType(base + ChangeChargingBehaviourModule.CHARGING_TYPE_SEP + ACTIONS[a]);
            }
        }
    }

    private int chooseAction(int state, int mask, boolean ownPlug) {
        List<Integer> feasible = new ArrayList<>();
        feasible.add(A_NONE);
        if (ownPlug) {
            feasible.add(1);                       // private plug: connector type is not a choice
        } else {
            for (int a = 1; a < ACTIONS.length; a++) {
                if ((mask & (1 << (a - 1))) != 0) feasible.add(a);
            }
        }
        if (random.nextDouble() < epsilon) {
            return feasible.get(random.nextInt(feasible.size()));
        }
        double[] row = qRow(state);
        int best = A_NONE;
        double bestV = Double.NEGATIVE_INFINITY;
        for (int a : feasible) {
            if (row[a] > bestV) { bestV = row[a]; best = a; }
        }
        return best;
    }

    private static double dwellSeconds(List<PlanElement> els, int idx) {
        Activity act = (Activity) els.get(idx);
        if (act.getEndTime().isUndefined()) return 36000.0;
        double end = act.getEndTime().seconds();
        for (int j = idx - 1; j >= 0; j--) {
            if (els.get(j) instanceof Activity) {
                Activity prev = (Activity) els.get(j);
                if (prev.getEndTime().isDefined()) {
                    return Math.max(0.0, end - prev.getEndTime().seconds());
                }
                break;
            }
        }
        return Math.max(0.0, end);
    }

    @Override
    public void finishReplanning() { }

    @Override
    public void reset(int iteration) { }

    /** Q-table size and exploration rate, for the per-iteration diagnostics. */
    public String stats() {
        return String.format("iter=%d states=%d epsilon=%.3f", iteration, q.size(), epsilon);
    }
}
