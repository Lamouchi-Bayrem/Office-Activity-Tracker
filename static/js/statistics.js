const zoneCountsContainer = document.getElementById('zoneCounts');
let chartInstance = null;

function initializeStatistics() {
    // Initialize Chart.js for visualizing zone statistics
    const ctx = document.createElement('canvas');
    ctx.id = 'zoneChart';
    zoneCountsContainer.appendChild(ctx);

    chartInstance = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: [],
            datasets: [{
                label: 'Employees per Zone',
                data: [],
                backgroundColor: 'rgba(54, 162, 235, 0.6)',
                borderColor: 'rgba(54, 162, 235, 1)',
                borderWidth: 1
            }]
        },
        options: {
            responsive: true,
            scales: {
                y: {
                    beginAtZero: true,
                    title: {
                        display: true,
                        text: 'Number of Employees'
                    }
                },
                x: {
                    title: {
                        display: true,
                        text: 'Zones'
                    }
                }
            },
            plugins: {
                legend: {
                    display: true,
                    position: 'top'
                }
            }
        }
    });
}

function updateDashboard(counts) {
    // Update zone counts text
    const textContainer = document.createElement('div');
    textContainer.className = 'zone-text-stats';
    textContainer.innerHTML = '<h4>Current Zone Statistics</h4>';
    for (const [zone, count] of Object.entries(counts)) {
        textContainer.innerHTML += `<p class="zone-stat">${zone}: ${count} employees</p>`;
    }

    // Remove old text stats if they exist
    const existingTextStats = zoneCountsContainer.querySelector('.zone-text-stats');
    if (existingTextStats) {
        existingTextStats.remove();
    }
    zoneCountsContainer.insertBefore(textContainer, zoneCountsContainer.firstChild);

    // Update chart data
    if (chartInstance) {
        chartInstance.data.labels = Object.keys(counts);
        chartInstance.data.datasets[0].data = Object.values(counts);
        chartInstance.update();
    }
}

// Initialize statistics when the page loads
document.addEventListener('DOMContentLoaded', initializeStatistics);