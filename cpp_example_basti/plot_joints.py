import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import ScalarFormatter
import sys
import os

def plot_joint_data(csv_file='joint_data.csv'):
    """Plot current and commanded joint configurations."""
    
    if not os.path.exists(csv_file):
        print(f"Error: {csv_file} not found!")
        return
    
    # Read the CSV file
    df = pd.read_csv(csv_file)
    
    if df.empty:
        print("No data to plot!")
        return
    
    # Create figure with subplots for each joint
    fig, axes = plt.subplots(2, 3, figsize=(14, 8))
    fig.suptitle('KUKA RSI Joint Positions (Absolute Values)', fontsize=14, fontweight='bold')
    
    joint_names = ['A1', 'A2', 'A3', 'A4', 'A5', 'A6']
    
    for i, (ax, joint) in enumerate(zip(axes.flat, joint_names)):
        current_col = f'current_{joint}'
        cmd_col = f'cmd_{joint}'
        
        ax.plot(df['cycle'], df[current_col], 'b-', label='Current (absolute)', linewidth=1.5)
        ax.plot(df['cycle'], df[cmd_col], 'r--', label='Commanded (absolute)', linewidth=1.5)
        
        # Disable scientific notation on y-axis and use plain numbers
        ax.yaxis.set_major_formatter(ScalarFormatter(useOffset=False))
        ax.ticklabel_format(style='plain', axis='y')
        
        # Add text showing the absolute values at start and end
        if len(df) > 0:
            start_current = df[current_col].iloc[0]
            end_current = df[current_col].iloc[-1]
            start_cmd = df[cmd_col].iloc[0]
            end_cmd = df[cmd_col].iloc[-1]
            
            # Annotate with absolute values
            ax.annotate(f'{start_current:.2f}°', xy=(df['cycle'].iloc[0], start_current),
                       fontsize=8, color='blue', ha='left')
            ax.annotate(f'{end_current:.2f}°', xy=(df['cycle'].iloc[-1], end_current),
                       fontsize=8, color='blue', ha='right')
            ax.annotate(f'{end_cmd:.2f}°', xy=(df['cycle'].iloc[-1], end_cmd),
                       fontsize=8, color='red', ha='right', va='bottom')
        
        ax.set_xlabel('Cycle')
        ax.set_ylabel('Angle (degrees)')
        ax.set_title(f'Joint {joint}')
        ax.legend(loc='best')
        ax.grid(True, alpha=0.3)
    
    plt.tight_layout()
    
    # Save the plot
    plot_file = 'joint_plot.png'
    plt.savefig(plot_file, dpi=150)
    print(f"Plot saved to {plot_file}")
    
    # Show the plot
    plt.show()


if __name__ == "__main__":
    csv_file = sys.argv[1] if len(sys.argv) > 1 else 'joint_data.csv'
    plot_joint_data(csv_file)
