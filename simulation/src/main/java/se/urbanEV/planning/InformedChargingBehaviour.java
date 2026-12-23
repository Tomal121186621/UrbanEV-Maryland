package se.urbanEV.planning;

import org.matsim.api.core.v01.Scenario;
import org.matsim.core.api.experimental.events.EventsManager;
import org.matsim.core.replanning.PlanStrategy;
import org.matsim.core.replanning.PlanStrategyImpl;
import org.matsim.core.replanning.selectors.ExpBetaPlanSelector;
import se.urbanEV.infrastructure.ChargingInfrastructureSpecification;

import javax.inject.Inject;
import javax.inject.Provider;

/**
 * Strategy provider for {@link InformedChargingBehaviourModule}.
 *
 * <p>Deliberately mirrors {@link ChangeChargingBehaviour} — same selector, same logit scale,
 * same event-handler registration — so that a run using this strategy differs from the stock
 * one only in the charging proposal distribution, and the two are directly comparable.
 */
public class InformedChargingBehaviour implements Provider<PlanStrategy> {

    private final EventsManager eventsManager;
    private final Scenario scenario;
    private final ChargingInfrastructureSpecification chargingInfrastructure;

    @Inject
    public InformedChargingBehaviour(EventsManager eventsManager, Scenario scenario,
                                     ChargingInfrastructureSpecification chargingInfrastructure) {
        this.eventsManager = eventsManager;
        this.scenario = scenario;
        this.chargingInfrastructure = chargingInfrastructure;
    }

    @Override
    public PlanStrategy get() {
        double logitScaleFactor = 1.0;
        PlanStrategyImpl.Builder builder = new PlanStrategyImpl.Builder(new ExpBetaPlanSelector<>(logitScaleFactor));
        InformedChargingBehaviourModule module =
                new InformedChargingBehaviourModule(scenario, chargingInfrastructure);
        builder.addStrategyModule(module);
        eventsManager.addHandler(module);
        return builder.build();
    }
}
