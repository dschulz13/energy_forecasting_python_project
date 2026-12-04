import pandas as pd
import numpy as np
import gc

# Helper functions

def to_decimal_year(x):
    dt = pd.to_datetime(x)
    year = dt.dt.year

    year_start = pd.to_datetime(year.astype(str) + '-01-01')
    next_year_start = pd.to_datetime((year + 1).astype(str) + '-01-01')
    return (dt - year_start) / (next_year_start - year_start) + year

# Reduction of memory usage (for int variables)
def reduce_mem_size(df, verbose = True):
    num_types = ['int8', 'int16', 'int32', 'int64']

    if verbose:
        old_mem = (df.memory_usage().sum() / 1024**2).item()

    for col in df.columns:
        col_type = str(df[col].dtypes)
        if col_type in num_types:
            col_min = df[col].min()
            col_max = df[col].max()
            if (col_min >= np.iinfo('int8').min) & (col_max <= np.iinfo('int8').max):
                df[col] = df[col].astype('int8')
            elif (col_min >= np.iinfo('int16').min) & (col_max <= np.iinfo('int16').max):
                df[col] = df[col].astype('int16')
            elif (col_min >= np.iinfo('int32').min) & (col_max <= np.iinfo('int32').max):
                df[col] = df[col].astype('int32')
            else:
                df[col] = df[col].astype('int64')

    if verbose:
        new_mem = (df.memory_usage().sum() / 1024**2).item()
        print(f'Old memory usage: {old_mem:.2f}MB; new memory usage: {new_mem:.2f}MB; reduction of {(abs(new_mem - old_mem)):.2f}MB ({(100 * (abs(new_mem - old_mem)) / old_mem):.2f}%)')

    return df

# Saves memory by adding to existing df1 instead of creating entirely merged df
def concat_merge(df1, df2, merge_on):
    merged_df = df1[merge_on]
    merged_df = merged_df.merge(df2, on = merge_on, how = 'left')
    new_cols = [col for col in list(merged_df) if col not in merge_on]
    df1[new_cols] = merged_df[new_cols]
    return df1

def create_time_variables(df):

    # Overal time point 1, 2, 3, ...
    df['Time'] = df.index.astype(int) + 1
    # Number of the day within the given month
    df['Day'] = df['Timestamp'].dt.day
    # Month number
    df['Month'] = df['Timestamp'].dt.month
    # Day within the week (1 for Monday, 2 for Tuesday, ...)
    df['Weekday'] = df['Timestamp'].dt.day_of_week + 1
    # Year number
    df['Year'] = df['Timestamp'].dt.year
    # Date as a string
    df['Date'] = df['Timestamp'].dt.date

    # The number of days within the given month
    df['Max_Day'] = df.groupby(['Year', 'Month'])['Day'].transform('max')
    df.loc[df['Max_Day'] == 8, 'Max_Day'] = 30  # Adjust for the last incomplete month

    # Relative position of the day within the given month
    df['Rel_Day_Month'] = (df['Day'] - 1) / (df['Max_Day'] - 1)

    # Clock variables like hour and minute
    df['Clock'] = df['Timestamp'].dt.time
    df['Hour'] = df['Clock'].apply(lambda x: int(str(x)[:2]))
    df['Minute'] = df['Clock'].apply(lambda x: int(str(x)[3:5]))

    # Summer- or winter time variable
    df['Summer_Winter_Time'] = (
        df['Timestamp']
            .dt.strftime('%z')
            .replace(r'\+0200', 'summer', regex = True)
            .replace(r'\+0100', 'winter', regex = True)
            .astype('category')
    )

    # Drop unnecessary variables
    df = df.drop(['Timestamp', 'Clock'], axis = 1)

    # Number of elements in the given day
    df['N_Elem_Day'] = df.groupby(['Year', 'Month', 'Day'])['Minute'].transform('count')
    print(df['N_Elem_Day'].unique())   # Checks out
    # Time point within the given day
    df['Time_Point_In_Day'] = df.groupby(['Year', 'Month', 'Day']).cumcount() + 1
    # Relative time point within the given day
    df['Rel_Time_Day'] = (df['Time_Point_In_Day'] - 1) / (df['N_Elem_Day'] - 1)
    # Day as decimal year
    df['Dec_Year'] = to_decimal_year(df['Date'])
    # Drop 'Date' variable
    df = df.drop(['Date'], axis = 1)

    # Reduce memory, save data frame, and garbage collection
    df = reduce_mem_size(df, verbose = False)
    df.to_feather('time-variables.feather')
    del(df)
    gc.collect()    
    
def create_calendar_variables(df):
    # Load data file generated via ChatGPT with German holidays by date, affected
    # regions, the estimated share of the population affected by the holiday, etc.
    holidays = pd.read_csv('germany_public_holidays_2015_2026.csv')
    # Format date column as datetime
    holidays['date'] = pd.to_datetime(holidays['date'], format = '%Y-%m-%d')
    holidays['date'] = holidays['date'].dt.tz_localize('Europe/Berlin')
    # Create one column describing exactly the affected areas
    holidays['affected_area'] = holidays['affected_states'] + ' # ' + holidays['scope']
    # Format some variables as category variables
    holidays['affected_area'] = holidays['affected_area'].astype('category')
    holidays['holiday_english'] = holidays['holiday_english'].astype('category')
    # Drop unnecessary variables
    holidays = holidays.drop(['holiday_german', 'affected_states', 'scope', 'notes', 'population_share_basis'], axis = 1)
    
    # From the input timestamps, generate a date variable (cutting off the time)
    df['date'] = pd.to_datetime(dataset['Timestamp'].dt.strftime('%Y-%m-%d'), format = '%Y-%m-%d')
    df['date'] = df['date'].dt.tz_localize('Europe/Berlin')
    # Left join the holiday data onto the timestamp data
    df = concat_merge(df, holidays, merge_on = ['date'])
    # Drop the pure date variable
    df = df.drop(['date'], axis = 1)
    # Make some variables string variables again
    df['holiday_english'] = df['holiday_english'].astype(str)
    df['affected_area'] = df['affected_area'].astype(str)
    # Set missings to 'none' (for string variables) or to 0.0 for the population share
    df.loc[pd.isna(df['holiday_english']), 'holiday_english'] = 'none'
    df.loc[pd.isna(df['affected_area']), 'affected_area'] = 'none'
    df.loc[pd.isna(df['population_share_germany_pct']), 'population_share_germany_pct'] = 0.0
    # Reformat string variables as category variables
    df['holiday_english'] = df['holiday_english'].astype('category')
    df['affected_area'] = df['affected_area'].astype('category')
    
    # Weekend indicator
    df['weekday'] = df['Timestamp'].dt.day_of_week + 1
    df['weekend'] = 'no'
    df.loc[(df['weekday'] >= 6), 'weekend'] = 'yes'
    df['weekend'] = df['weekend'].astype('category')

    # Working day indicator
    df['workingday'] = 'yes'
    df.loc[(df['weekday'] == 7) | (df['holiday_english'] != 'none'), 'workingday'] = 'no'
    df = df.drop(['weekday'], axis = 1)

    # Save as feather file
    df.to_feather('calendar-variables.feather')
    # Delete and clean
    del(df, holidays)
    gc.collect()

def create_lag_features(df, df_lag):
    df['timestamp_no_tz'] = pd.to_datetime(df['Timestamp'].dt.strftime('%Y-%m-%d %H:%M:%S'), format = '%Y-%m-%d %H:%M:%S')
    final_lag_df = concat_merge(df, df_lag, merge_on = ['timestamp_no_tz'])
    final_lag_df = final_lag_df.drop(['timestamp_no_tz'], axis = 1)
    final_lag_df.to_feather('lag-variables.feather')
    del(df)
    gc.collect()

check = pd.read_feather('calendar-variables.feather')
# Load data
dataset = pd.read_feather('German_Energy_Consumption_20181001_to_20261108.feather')

# Create data frame with time-related variables
create_time_variables(dataset[['Timestamp']])

# Create calendar variables
create_calendar_variables(dataset[['Timestamp']])

# Lag lookup-table
df_lag = dataset.copy()
df_lag['Timestamp'] = pd.to_datetime(df_lag['Timestamp'].dt.strftime('%Y-%m-%d %H:%M:%S'), format = '%Y-%m-%d %H:%M:%S')
df_lag['Timediff'] = df_lag['Timestamp'].diff()
df_lag['Timediff'].unique()
df_lag['Timediff'] = df_lag['Timediff'].astype('str')
df_lag.loc[df_lag['Timediff'] == '0 days 00:15:00', 'Timediff'] = '15'
df_lag.loc[df_lag['Timediff'] == '-1 days +23:15:00', 'Timediff'] = '-45'
df_lag.loc[df_lag['Timediff'] == '0 days 01:15:00', 'Timediff'] = '75'
df_lag['Timediff'] = df_lag['Timediff'].astype('Int64')
df_lag.loc[0, 'Timediff'] = 15

### Interpolate missings
idx = df_lag.loc[df_lag['Timediff'] == 75, 'Timestamp'].index
x = np.array([1, 2, 3, 4])
upd_times = ['02:00:00', '02:15:00', '02:30:00', '02:45:00']
for i in idx:
    y_interp = np.interp(x = x, xp = np.array([0, 5]), fp = df_lag.loc[[i - 1, i], 'Value'].to_numpy())
    date = df_lag.loc[i, 'Timestamp'].strftime('%Y-%m-%d')
    new_dates = np.array([date + ' ' + tvals for tvals in upd_times])
    df_add = pd.DataFrame({
        'Timestamp': new_dates,
        'Value': y_interp,
        'Timediff': 15,
    })
    df_add['Timestamp'] = pd.to_datetime(df_add['Timestamp'], format = '%Y-%m-%d %H:%M:%S')
    df_lag.loc[i, 'Timediff'] = 15
    df_lag = pd.concat([df_lag, df_add], axis = 0, ignore_index = True)

df_lag = (
    df_lag
        .reset_index(drop = True)
)

### Average over duplicate time points
idx = df_lag.loc[df_lag['Timediff'] == -45, 'Timestamp'].index[::-1]
for i in idx:
    x = df_lag.loc[i:(i + 3), 'Timestamp'].copy().reset_index(drop = True)
    print(x)
    y = df_lag.loc[i:(i + 3), 'Value'].copy().reset_index(drop = True)
    for j in range(0, 4):
        y[j] = (df_lag.loc[i + j, 'Value'] + df_lag.loc[i + j - 4, 'Value']) / 2
        df_add = pd.DataFrame({
            'Timestamp': x,
            'Value': y,
            'Timediff': 15
        })
    df_lag = df_lag.drop(list(range(i - 4, i + 4)), axis = 0)
    df_lag = pd.concat([df_lag, df_add], axis = 0, ignore_index = True)

df_lag = (
    df_lag
        .sort_values(by = ['Timestamp'], axis = 0, ascending = True)
        .reset_index(drop = True)
        .drop(['Timediff'], axis = 1)
)

### Create actual lag variables
min_lag = 672       # Exactly one week back
max_lag = 685       # One week and extra thirteen 15-minute intervals back
lag_list = list(range(min_lag, max_lag + 1))
for lag in range(672 + 96, 672 + 15 * 96, 96):    # Exactly going back one day, two days, ...,
    lag_list.append(lag)                          # fourteen days from the day one week back

# Actually assign the lag variables
for lag in lag_list:
    df_lag['lag_' + str(lag)] = df_lag['Value'].shift(lag)

### Rolling mean and sd features (in units of quarters)
num_quarter_list = [4, 12, 48, 96, 2 * 96, 3 * 96]   # number of past quarters to consider
                                                     # for rolling features (one hour, three hours,
                                                     # 12 hours, 24 hours, two days, three days) from
                                                     # values shifted by one week

for num_quarter in num_quarter_list:
    df_lag['roll_mean_quarter_' + str(num_quarter)] = df_lag['Value'].shift(672).rolling(num_quarter).mean()
    df_lag['roll_sd_quarter_' + str(num_quarter)] = df_lag['Value'].shift(672).rolling(num_quarter).std()

### Rolling mean and sd features (in units of days)
num_day_list = [7, 14, 30, 60, 180]

df_lag['time_of_day'] = df_lag['Timestamp'].dt.strftime('%H:%M:%S').astype('category')
df_lag['weekday'] = df_lag['Timestamp'].dt.day_of_week

for num_day in num_day_list:
    df_lag['roll_mean_day_' + str(num_day)] = df_lag.groupby(['time_of_day'])['Value'].transform(
        lambda x: x.shift(7).rolling(num_day).mean()
    )
    df_lag['roll_sd_day_' + str(num_day)] = df_lag.groupby(['time_of_day'])['Value'].transform(
        lambda x: x.shift(7).rolling(num_day).std()
    )

### Rolling mean and sd features (in units of weeks)
num_week_list = [4, 8, 12, 16, 20]

df_lag['weekday'] = df_lag['Timestamp'].dt.day_of_week

for num_week in num_week_list:
    df_lag['roll_mean_week_' + str(num_week)] = df_lag.groupby(['weekday', 'time_of_day'])['Value'].transform(
        lambda x: x.shift(1).rolling(num_week).mean()
    )
    df_lag['roll_sd_week_' + str(num_week)] = df_lag.groupby(['weekday', 'time_of_day'])['Value'].transform(
        lambda x: x.shift(1).rolling(num_week).std()
    )

df_lag = df_lag.drop(['weekday', 'time_of_day', 'Value'], axis = 1)
df_lag = df_lag.rename(columns = {'Timestamp': 'timestamp_no_tz'})

###########

create_lag_features(dataset[['Timestamp']], df_lag)

# Price variables
price_df = pd.read_feather('German_Energy_Market_Price_20181001_to_20261108.feather')
price_df = price_df.rename(columns = {'Value': 'Price'})
price_df = reduce_mem_size(price_df)

price_df['Year'] = price_df['Timestamp'].dt.year
price_df['Month'] = price_df['Timestamp'].dt.month
price_df['Week'] = price_df['Timestamp'].dt.isocalendar().week
price_df['Day'] = price_df['Timestamp'].dt.day
price_df['Max_Price_Year'] = price_df.groupby(['Year'])['Price'].transform('max')
price_df['Min_Price_Year'] = price_df.groupby(['Year'])['Price'].transform('min')
price_df['Max_Price_Month'] = price_df.groupby(['Year', 'Month'])['Price'].transform('max')
price_df['Min_Price_Month'] = price_df.groupby(['Year', 'Month'])['Price'].transform('min')
price_df['Max_Price_Week'] = price_df.groupby(['Year', 'Week'])['Price'].transform('max')
price_df['Min_Price_Week'] = price_df.groupby(['Year', 'Week'])['Price'].transform('min')
price_df['Max_Price_Day'] = price_df.groupby(['Year', 'Month', 'Day'])['Price'].transform('max')
price_df['Min_Price_Day'] = price_df.groupby(['Year', 'Month', 'Day'])['Price'].transform('min')
