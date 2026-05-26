const vehicleEmissions = {

    car:120,
    bus:80,
    motorcycle:90,
    train:30,
    bicycle:0,
    electric_car:40

};

const rangeInput = document.getElementById("distance");
const distanceValue = document.getElementById("distanceValue");
const distanceManual = document.getElementById("distanceManual");

rangeInput.addEventListener("input", () => {

    distanceValue.textContent =
        rangeInput.value + " km";

    distanceManual.value =
        rangeInput.value;

});

distanceManual.addEventListener("input", () => {

    if(distanceManual.value){

        rangeInput.value =
            distanceManual.value;

        distanceValue.textContent =
            distanceManual.value + " km";

    }

});

async function calculateEmission(){

    const vehicle =
        document.querySelector('input[name="vehicle"]:checked');

    const distance =
        parseFloat(distanceManual.value)
        || parseFloat(rangeInput.value);

    if(!vehicle || !distance){

        alert("Select vehicle and distance");

        return;

    }

    const emissionPerKm =
        vehicleEmissions[vehicle.value];

    const totalEmission =
        (emissionPerKm * distance) / 1000;

    const treesNeeded =
        Math.ceil(totalEmission * 0.5);

    const carEquivalent =
        (totalEmission / 0.12).toFixed(1);

    const electricityUsed =
        (distance * 0.15).toFixed(2);

    try{

        const response = await fetch("/api/transport", {

            method:"POST",

            headers:{
                "Content-Type":"application/json"
            },

            body:JSON.stringify({

                mode: vehicle.value,
                distance_km: distance,
                notes: "Website Calculator"

            })

        });

        const result = await response.json();

        console.log(result);

    }catch(error){

        console.log(error);

    }

    document.getElementById("emissionValue")
        .textContent = totalEmission.toFixed(2);

    document.getElementById("emissionPerKm")
        .textContent = emissionPerKm;

    document.getElementById("treesNeeded")
        .textContent = treesNeeded;

    document.getElementById("carEquivalent")
        .textContent = carEquivalent;

    document.getElementById("electricityUsed")
        .textContent = electricityUsed;

    document.getElementById("resultPlaceholder")
        .style.display = "none";

    document.getElementById("resultContent")
        .classList.add("show");

}