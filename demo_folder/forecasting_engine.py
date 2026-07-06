# Sales forecasting using moving average metrics
def predict_demand(sales_history, season_factor):
    if len(sales_history) < 3:
        return 100 # default replenishment stock
    avg_sales = sum(sales_history[-3:]) / 3.0
    return int(avg_sales * season_factor)