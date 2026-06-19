CREATE TABLE IF NOT EXISTS emission_factors (
    id INT AUTO_INCREMENT PRIMARY KEY,
    factor_key VARCHAR(64) NOT NULL,
    factor_group VARCHAR(32) NOT NULL,
    label VARCHAR(120) NOT NULL,
    step_index TINYINT NULL,
    factor_value DECIMAL(12,4) NOT NULL,
    unit VARCHAR(32) NOT NULL DEFAULT 'percent',
    notes TEXT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_emission_factors_key (factor_key),
    INDEX idx_emission_factors_group (factor_group),
    INDEX idx_emission_factors_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

INSERT IGNORE INTO emission_factors (factor_key, factor_group, label, step_index, factor_value, unit, notes) VALUES
('transport_car_use_reduction_pct_per_slider_pct', 'transport', 'Car use reduction efficiency', NULL, 0.7500, 'percent', 'Each slider point trims about 0.75% of transport emissions.'),
('transport_transit_day_reduction_pct', 'transport', 'Transit day reduction', NULL, 5.0000, 'percent', 'Each transit day trims about 5% of transport emissions.'),
('electricity_green_mix_reduction_pct_per_slider_pct', 'electricity', 'Green electricity reduction efficiency', NULL, 0.8000, 'percent', 'Each slider point trims about 0.8% of electricity emissions.'),
('trees_absorbed_per_year', 'environment', 'Trees absorbed per year', NULL, 21.0000, 'kg CO2/year', 'Standard tree absorption constant.'),
('fuel_cost_per_km', 'economics', 'Fuel cost per km', NULL, 0.1200, 'currency/km', 'Cost used for transport savings estimation.'),
('car_co2_per_km', 'transport', 'Car CO2 per km', NULL, 0.1920, 'kg CO2/km', 'Average car emissions used to translate savings into cost.'),
('diet_meat_heavy', 'diet', 'Meat-heavy', 0, 0.0000, 'percent', 'Diet slider step 0'),
('diet_omnivore', 'diet', 'Omnivore', 1, 20.0000, 'percent', 'Diet slider step 1'),
('diet_vegetarian', 'diet', 'Vegetarian', 2, 45.0000, 'percent', 'Diet slider step 2'),
('diet_vegan', 'diet', 'Vegan', 3, 70.0000, 'percent', 'Diet slider step 3');
