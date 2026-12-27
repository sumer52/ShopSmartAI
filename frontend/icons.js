import { createElement, Plus, X, Menu, Search, Heart, SlidersHorizontal, Info, UserRound, Laptop, Smartphone, Headphones, ShoppingBag, ArrowUp, Check, ArrowLeftRight } from 'lucide';
const icons={plus:Plus,x:X,menu:Menu,search:Search,heart:Heart,sliders:SlidersHorizontal,info:Info,user:UserRound,laptop:Laptop,phone:Smartphone,headphones:Headphones,bag:ShoppingBag,arrow:ArrowUp,check:Check,compare:ArrowLeftRight};
export function icon(name){return createElement(icons[name]||Info,{class:'icon','aria-hidden':'true',width:'19',height:'19','stroke-width':'1.7'})}
export function hydrateIcons(root=document){root.querySelectorAll('[data-icon]').forEach(node=>{node.replaceChildren(icon(node.dataset.icon));node.removeAttribute('data-icon')})}
